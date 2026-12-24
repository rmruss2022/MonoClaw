#!/usr/bin/env node

const http = require('http');
const fs = require('fs');
const path = require('path');
const { Pool } = require('pg');

// Postgres connection (firecrawl call log)
const pgPool = new Pool({
  user: 'claw',
  database: 'monoclaw_logs',
  host: '127.0.0.1',
  port: 5432,
  max: 5,
  idleTimeoutMillis: 30000
});
pgPool.on('error', err => console.error('[pg] pool error:', err.message));
const { exec } = require('child_process');
const util = require('util');
const _exec = util.promisify(exec);
const EXEC_ENV = { ...process.env, PATH: "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:" + (process.env.PATH || "") };
const execPromise = (cmd, opts) => _exec(cmd, { env: EXEC_ENV, ...opts });

const PORT = 18795;
const HOME_DIR = process.env.HOME || '/Users/matthew';
const OPENCLAW_DIR = path.join(HOME_DIR, '.openclaw');
const LOG_PATH = path.join(OPENCLAW_DIR, 'logs/gateway.log');
const ERR_LOG_PATH = path.join(OPENCLAW_DIR, 'logs/gateway.err.log');
const SWARM_SESSIONS_PATH = path.join(OPENCLAW_DIR, 'agents/swarm/sessions/sessions.json');
const DELIVERY_QUEUE_PATH = path.join(OPENCLAW_DIR, 'delivery-queue');
const PRESSURE_LOOKBACK_MIN = 10;
const PRESSURE_TAIL_BYTES = 512 * 1024;

// Cache for openclaw status (expensive operation)
let statusCache = null;
let statusCacheTime = 0;
const STATUS_CACHE_TTL = 10000; // 10 seconds

// Cache for entire system data (very expensive - multiple API calls)
let systemDataCache = null;
let systemDataCacheTime = 0;
const SYSTEM_DATA_CACHE_TTL = 15000; // 15 seconds

function safeReadJson(filePath) {
    try {
        return JSON.parse(fs.readFileSync(filePath, 'utf-8'));
    } catch {
        return null;
    }
}

function readFileTail(filePath, maxBytes = PRESSURE_TAIL_BYTES) {
    try {
        const stats = fs.statSync(filePath);
        const size = stats.size;
        const start = Math.max(0, size - maxBytes);
        const length = size - start;
        const fd = fs.openSync(filePath, 'r');
        const buffer = Buffer.alloc(length);
        fs.readSync(fd, buffer, 0, length, start);
        fs.closeSync(fd);
        return buffer.toString('utf-8');
    } catch {
        return '';
    }
}

function parseTimestampFromLine(line) {
    // Logs are expected to start with an ISO timestamp.
    const token = line.trim().split(' ')[0] || '';
    const ts = Date.parse(token);
    return Number.isFinite(ts) ? ts : null;
}

function getRecentCount(lines, predicate, windowMs, nowMs) {
    return lines.filter(line => {
        const ts = parseTimestampFromLine(line);
        if (!ts) return false;
        if ((nowMs - ts) > windowMs) return false;
        return predicate(line);
    }).length;
}

function getRecentMax(lines, predicate, valueExtractor, windowMs, nowMs) {
    let maxValue = 0;
    for (const line of lines) {
        const ts = parseTimestampFromLine(line);
        if (!ts || (nowMs - ts) > windowMs) continue;
        if (!predicate(line)) continue;
        const value = valueExtractor(line);
        if (Number.isFinite(value) && value > maxValue) {
            maxValue = value;
        }
    }
    return maxValue;
}

function getLatestQueueAhead(lines, windowMs, nowMs) {
    let latestTs = -1;
    let latestAhead = null;
    const bounded = Number.isFinite(windowMs);
    for (const line of lines) {
        const ts = parseTimestampFromLine(line);
        if (!ts) continue;
        if (bounded && (nowMs - ts) > windowMs) continue;
        const m = line.match(/queueAhead=(\d+)/);
        if (!m) continue;
        if (ts > latestTs) {
            latestTs = ts;
            latestAhead = parseInt(m[1], 10) || 0;
        }
    }
    return { latestAhead, latestTimestamp: latestTs > 0 ? latestTs : null };
}

const HEARTBEAT_RE = /heartbeat: webhooks=(\d+)\/(\d+)\/(\d+) active=(\d+) waiting=(\d+) queued=(\d+)/;

function getLatestDiagnosticHeartbeat(lines, windowMs, nowMs) {
    let latestTs = -1;
    let result = null;
    for (const line of lines) {
        const ts = parseTimestampFromLine(line);
        if (!ts) continue;
        if (Number.isFinite(windowMs) && (nowMs - ts) > windowMs) continue;
        const m = line.match(HEARTBEAT_RE);
        if (!m) continue;
        if (ts > latestTs) {
            latestTs = ts;
            result = {
                active: parseInt(m[4], 10),
                waiting: parseInt(m[5], 10),
                queued: parseInt(m[6], 10),
                webhooks: { received: parseInt(m[1], 10), processed: parseInt(m[2], 10), errors: parseInt(m[3], 10) },
                ts: latestTs
            };
        }
    }
    return result;
}

function countDeliveryQueueFiles() {
    try {
        const entries = fs.readdirSync(DELIVERY_QUEUE_PATH);
        // Count only .json files (exclude 'failed' subdirectory and non-json)
        return entries.filter(e => e.endsWith('.json')).length;
    } catch {
        return 0;
    }
}

async function getPressureSignals() {
    const nowMs = Date.now();
    const lookbackMs = PRESSURE_LOOKBACK_MIN * 60 * 1000;

    const sessionsJson = safeReadJson(SWARM_SESSIONS_PATH) || {};
    const swarmMain = sessionsJson['agent:swarm:main'] || {};
    const contextTokens = swarmMain.contextTokens || 0;
    const totalTokens = swarmMain.totalTokens || swarmMain.inputTokens || 0;
    const contextPct = contextTokens > 0 ? Math.round((totalTokens / contextTokens) * 100) : 0;
    const compactions = swarmMain.compactionCount || 0;
    const gatewayLines = readFileTail(LOG_PATH).split('\n').filter(Boolean);
    const errLines = readFileTail(ERR_LOG_PATH).split('\n').filter(Boolean);

    const orderingConflicts = getRecentCount(
        gatewayLines,
        line => line.toLowerCase().includes('message ordering conflict'),
        lookbackMs,
        nowMs
    );
    const noReplyEvents = getRecentCount(
        gatewayLines,
        line => line.includes('No reply from agent.'),
        lookbackMs,
        nowMs
    );
    const restarts = getRecentCount(
        gatewayLines,
        line => line.includes('[gateway] received SIGUSR1; restarting'),
        lookbackMs,
        nowMs
    );
    const serviceRestartDisconnects = getRecentCount(
        gatewayLines,
        line => line.includes('reason=service restart'),
        lookbackMs,
        nowMs
    );
    const swarmLaneWaitMaxMs = getRecentMax(
        errLines,
        line => line.includes('lane wait exceeded: lane=session:agent:swarm:main'),
        line => {
            const m = line.match(/waitedMs=(\d+)/);
            return m ? parseInt(m[1], 10) : 0;
        },
        lookbackMs,
        nowMs
    );
    const embeddedTimeouts = getRecentCount(
        errLines,
        line => line.includes('[agent/embedded] embedded run timeout') && line.includes('8dd498f8-43de-43f7-9c05-21de1775a34c'),
        lookbackMs,
        nowMs
    );
    const gatewayQueueMaxAhead = getRecentMax(
        errLines,
        line => line.includes('[diagnostic] lane wait exceeded:'),
        line => {
            const m = line.match(/queueAhead=(\d+)/);
            return m ? parseInt(m[1], 10) : 0;
        },
        lookbackMs,
        nowMs
    );
    const gatewayQueueLatest = getLatestQueueAhead(errLines, lookbackMs, nowMs);
    const gatewayQueueLatestAny = getLatestQueueAhead(errLines, Number.POSITIVE_INFINITY, nowMs);
    const inferredQueueFloor = (orderingConflicts > 0 || noReplyEvents > 0) ? 1 : 0;
    const effectiveLatestAhead = gatewayQueueLatest.latestAhead !== null
        ? gatewayQueueLatest.latestAhead
        : (inferredQueueFloor > 0 ? inferredQueueFloor : null);

    // Diagnostic heartbeat: real-time queue telemetry (every ~30s when diagnostics enabled)
    const heartbeat = getLatestDiagnosticHeartbeat(gatewayLines, lookbackMs, nowMs);
    const heartbeatAny = getLatestDiagnosticHeartbeat(gatewayLines, Number.POSITIVE_INFINITY, nowMs);
    const heartbeatAgeSec = heartbeat ? Math.max(0, Math.round((nowMs - heartbeat.ts) / 1000)) : null;
    const heartbeatFresh = heartbeatAgeSec !== null && heartbeatAgeSec < 90;

    // Outbound delivery queue: count pending files on disk
    const deliveryPending = countDeliveryQueueFiles();

    const gatewayQueue = {
        // Primary: diagnostic heartbeat (real-time session queue depth)
        sessionActive: heartbeat ? heartbeat.active : null,
        sessionWaiting: heartbeat ? heartbeat.waiting : null,
        sessionQueued: heartbeat ? heartbeat.queued : null,
        heartbeatAgeSec,
        heartbeatFresh,
        // Outbound delivery queue (filesystem)
        deliveryPending,
        // Legacy: lane-wait log parsing (reactive fallback)
        latestAhead: effectiveLatestAhead,
        maxAhead: gatewayQueueMaxAhead,
        telemetryFresh: gatewayQueueLatest.latestTimestamp !== null,
        telemetryAgeSec: gatewayQueueLatest.latestTimestamp ? Math.max(0, Math.round((nowMs - gatewayQueueLatest.latestTimestamp) / 1000)) : null,
        inferred: gatewayQueueLatest.latestTimestamp === null && inferredQueueFloor > 0,
        inferredReason: gatewayQueueLatest.latestTimestamp === null && inferredQueueFloor > 0
            ? (orderingConflicts > 0 ? 'message_ordering_conflict' : 'no_reply_events')
            : null,
        lastObservedAhead: gatewayQueueLatestAny.latestAhead,
        lastObservedAgeSec: gatewayQueueLatestAny.latestTimestamp ? Math.max(0, Math.round((nowMs - gatewayQueueLatestAny.latestTimestamp) / 1000)) : null,
        // Last-ever heartbeat (for "last seen" display when current window is empty)
        lastHeartbeat: heartbeatAny ? {
            active: heartbeatAny.active,
            waiting: heartbeatAny.waiting,
            queued: heartbeatAny.queued,
            ageSec: Math.max(0, Math.round((nowMs - heartbeatAny.ts) / 1000))
        } : null
    };

    const gatewayMemory = await (async () => {
        const thresholds = {
            goodMaxMb: 600,
            elevatedMaxMb: 1024,
            highMaxMb: 1800
        };
        try {
            // Find gateway process using ps (lsof not available on all systems)
            const { stdout: psStdout } = await execPromise('ps aux | grep "[o]penclaw-gateway" | awk \'{print $2}\'');
            const pid = parseInt((psStdout || '').trim().split('\n')[0] || '', 10);
            if (!Number.isFinite(pid)) {
                return { pid: null, memoryMb: null, band: 'UNKNOWN', score: 0, thresholds };
            }

            const { stdout: rssStdout } = await execPromise(`ps -o rss= -p ${pid}`);
            const rssKb = parseInt((rssStdout || '').trim().split(/\s+/)[0] || '', 10);
            if (!Number.isFinite(rssKb)) {
                return { pid, memoryMb: null, band: 'UNKNOWN', score: 0, thresholds };
            }

            const memoryMb = Math.round(rssKb / 1024);
            let band = 'GOOD';
            let score = 0;
            if (memoryMb >= thresholds.highMaxMb) {
                band = 'CRITICAL';
                score = 30;
            } else if (memoryMb >= thresholds.elevatedMaxMb) {
                band = 'HIGH';
                score = 18;
            } else if (memoryMb >= thresholds.goodMaxMb) {
                band = 'ELEVATED';
                score = 8;
            }

            return { pid, memoryMb, band, score, thresholds };
        } catch {
            return { pid: null, memoryMb: null, band: 'UNKNOWN', score: 0, thresholds };
        }
    })();

    // Lightweight risk scoring: 0-100
    let risk = 0;
    risk += Math.min(contextPct, 100) * 0.35;               // up to 35
    // Queue congestion: prefer heartbeat data, fall back to lane-wait logs
    const queueDepthForRisk = heartbeatFresh ? (heartbeat.queued || 0) : gatewayQueueMaxAhead;
    risk += Math.min(queueDepthForRisk * 8, 24);            // up to 24
    risk += Math.min(orderingConflicts * 10, 20);           // up to 20
    risk += Math.min(restarts * 25, 25);                    // up to 25
    risk += Math.min(serviceRestartDisconnects * 10, 10);   // up to 10
    risk += Math.min(noReplyEvents * 5, 10);                // up to 10
    risk += swarmLaneWaitMaxMs >= 60000 ? 12 : swarmLaneWaitMaxMs >= 30000 ? 6 : 0;
    risk += Math.min(embeddedTimeouts * 6, 12);             // up to 12
    risk += gatewayMemory.score || 0;
    risk = Math.min(100, Math.round(risk));

    let band = 'LOW';
    if (risk >= 75) band = 'CRITICAL';
    else if (risk >= 50) band = 'HIGH';
    else if (risk >= 25) band = 'MEDIUM';

    return {
        riskScore: risk,
        riskBand: band,
        lookbackMinutes: PRESSURE_LOOKBACK_MIN,
        context: {
            used: totalTokens,
            limit: contextTokens,
            pct: contextPct,
            compactions
        },
        gatewayQueue,
        events: {
            orderingConflicts,
            noReplyEvents,
            restarts,
            serviceRestartDisconnects,
            swarmLaneWaitMaxMs,
            embeddedTimeouts
        },
        gatewayMemory
    };
}

function getAvailableModels(config) {
    const models = [];
    
    // Anthropic models (check both env and auth profiles)
    const hasAnthropic = config.env?.ANTHROPIC_API_KEY || 
                        Object.keys(config.auth?.profiles || {}).some(k => k.startsWith('anthropic'));
    if (hasAnthropic) {
        models.push('anthropic/claude-sonnet-4-5');
        models.push('anthropic/claude-opus-4');
        models.push('anthropic/claude-3.5-sonnet');
    }
    
    // OpenAI models (check both env and auth profiles)
    const hasOpenAI = config.env?.OPENAI_API_KEY ||
                     Object.keys(config.auth?.profiles || {}).some(k => k.startsWith('openai'));
    if (hasOpenAI) {
        models.push('openai/gpt-4o');
        models.push('openai/gpt-4o-mini');
        models.push('openai/o1');
        models.push('openai/o1-mini');
    }
    
    // NVIDIA models - check custom configuration
    if (config.env?.NVIDIA_API_KEY && config.models?.providers?.nvidia) {
        // Add custom NVIDIA models from config
        const nvidiaModels = config.models.providers.nvidia.models || [];
        nvidiaModels.forEach(m => {
            models.push(`nvidia/${m.id}`);
        });
        
        // Add common NVIDIA models if none configured
        if (nvidiaModels.length === 0) {
            models.push('nvidia/llama-3.1-nemotron-70b');
            models.push('nvidia/qwen-qwq');
        }
    }
    
    // DeepSeek models
    if (config.env?.DEEPSEEK_API_KEY) {
        models.push('deepseek/deepseek-chat');
        models.push('deepseek/deepseek-reasoner');
    }
    
    return models;
}

async function isGmailEnabled() {
    try {
        const { stdout } = await Promise.race([
            execPromise('openclaw cron list --json'),
            new Promise((_, reject) => setTimeout(() => reject(new Error('cron list timeout')), 3000))
        ]);
        const cronData = JSON.parse(stdout);
        const gmailJob = cronData.jobs?.find(j => j.id === '3956a4f1-f07b-4ce6-869d-5d69664debb2');
        return gmailJob?.enabled || false;
    } catch (error) {
        console.error('Failed to check Gmail status:', error.message);
        return false;
    }
}

async function toggleGmail(enabled) {
    try {
        const enableFlag = enabled ? 'true' : 'false';
        await execPromise(`openclaw cron update 3956a4f1-f07b-4ce6-869d-5d69664debb2 --patch '{"enabled":${enableFlag}}'`);
        return { success: true, enabled };
    } catch (error) {
        console.error('Failed to toggle Gmail:', error.message);
        return { success: false, error: error.message };
    }
}

async function getSystemData() {
    // Check cache first
    const now = Date.now();
    if (systemDataCache && (now - systemDataCacheTime) < SYSTEM_DATA_CACHE_TTL) {
        return systemDataCache;
    }
    
    try {
        // Read config
        const configPath = path.join(process.env.HOME, '.openclaw/openclaw.json');
        const config = JSON.parse(fs.readFileSync(configPath, 'utf-8'));
        
        // Check actual service health (port-based, more reliable than LaunchAgent)
        // Run all port checks in parallel for speed
        const [voiceServerOnline, jobDashboard, ravesDashboard, tokenTracker, 
               missionControl, activityHub, moltbookDash, agentSwarmDash, 
               visionController, skillBuilderDash, dockerDash, monoclawDash, cannonService, contextManager,
               commandHubAPI, jobsApp, ravesApp, arbitrageScanner, firecrawlStatus] = await Promise.all([
            checkPort(18790),
            checkPort(18791),
            checkPort(18793),
            checkPort(18794),
            checkPort(18795),
            checkPort(18796),
            checkPort(18797),
            checkPort(18798),
            checkPort(18799),
            checkPort(18803),
            checkPort(9092),
            checkPort(18802),
            checkPort(18801),
            checkPort(18800),
            checkPort(3001),
            checkPort(3003),
            checkPort(3004),
            checkPort(3005),
            checkFirecrawl()
        ]);
        const voiceHealth = voiceServerOnline ? 'healthy' : 'down';
        
        // Get cron jobs and parse status (both async)
        const cronJobs = await getCronJobs();
        const statusData = await parseOpenClawStatus();
        const pressure = await getPressureSignals();
        const codeStats = await getCodeStats();
        
        const data = {
            gateway: {
                port: config.gateway.port,
                mode: config.gateway.mode,
                bind: config.gateway.bind
            },
            system: {
                os: `macOS ${process.platform}`,
                node: process.version
            },
            model: {
                primary: config.agents.defaults.model?.primary || 'Not set',
                contextWindow: statusData.contextWindow || '195k',
                provider: (config.agents.defaults.model?.primary || '').split('/')[0] || 'anthropic',
                available: getAvailableModels(config)
            },
            session: {
                active: statusData.sessions || 1,
                tokensUsed: statusData.tokensUsed || '93k',
                tokensTotal: statusData.tokensTotal || '1000k',
                usagePercent: statusData.usagePercent || 9,
                lastActivity: statusData.lastActivity || '1m ago'
            },
            heartbeat: config.agents.defaults.heartbeat?.every || '30m',
            workspace: config.agents.defaults.workspace,
            channels: [
                {
                    name: 'Telegram',
                    state: config.channels.telegram ? 'OK' : 'OFF',
                    detail: config.channels.telegram ? `Bot configured, ${statusData.telegramAccounts || 1} account(s) paired` : 'Not configured'
                },
                {
                    name: 'Discord',
                    state: config.channels.discord?.enabled ? 'OK' : 'OFF',
                    detail: config.channels.discord?.enabled ? `Bot connected, ${config.channels.discord.groupPolicy || 'allowlist'} policy` : 'Disabled'
                },
                {
                    name: 'iMessage',
                    state: config.channels.imessage?.enabled ? 'WARN' : 'OFF',
                    detail: config.channels.imessage?.enabled ? 'Enabled (imsg CLI configured)' : 'Disabled'
                }
            ],
            services: [
                {
                    name: 'Gateway',
                    running: true,
                    detail: `Port ${config.gateway.port}, LaunchAgent`
                },
                {
                    name: 'Voice Server',
                    running: voiceServerOnline,
                    health: voiceHealth,
                    detail: voiceServerOnline ? `Port 18790, ${voiceHealth}` : 'Stopped'
                },
                {
                    name: 'Cron Dashboard',
                    running: missionControl,
                    detail: missionControl ? `Port 18795/cron` : 'Stopped'
                },
                {
                    name: 'Raves Dashboard',
                    running: ravesApp,
                    detail: ravesApp ? `Port 3004` : 'Stopped'
                },
                {
                    name: 'Arbitrage Scanner',
                    running: arbitrageScanner,
                    detail: arbitrageScanner ? `Port 3005` : 'Stopped'
                },
                {
                    name: 'Token Tracker',
                    running: tokenTracker,
                    detail: tokenTracker ? `Port 18794` : 'Stopped'
                },
                {
                    name: 'Mission Control',
                    running: missionControl,
                    detail: missionControl ? `Port 18795 (this dashboard)` : 'Stopped'
                },
                {
                    name: 'Activity Hub',
                    running: activityHub,
                    detail: activityHub ? `Port 18796` : 'Stopped'
                },
                {
                    name: 'Moltbook Dashboard',
                    running: moltbookDash,
                    detail: moltbookDash ? `Port 18797` : 'Stopped'
                },
                {
                    name: 'MonoClaw Dashboard',
                    running: monoclawDash,
                    detail: monoclawDash ? `Port 18802` : 'Stopped'
                },
                {
                    name: 'Vision Controller',
                    running: visionController,
                    detail: visionController ? `Port 18799` : 'Stopped'
                },
                {
                    name: 'Firecrawl',
                    running: firecrawlStatus.online,
                    detail: firecrawlStatus.online ? `API · ${firecrawlStatus.key}` : (firecrawlStatus.reason || `HTTP ${firecrawlStatus.status || 'down'}`)
                },
                {
                    name: 'Skill Builder Dashboard',
                    running: skillBuilderDash,
                    detail: skillBuilderDash ? `Port 18803` : 'Stopped'
                },
                {
                    name: 'Docker Agent Dashboard',
                    running: dockerDash,
                    detail: dockerDash ? `Port 9092` : 'Stopped'
                },
                {
                    name: 'Agent Swarm Dashboard',
                    running: agentSwarmDash,
                    detail: agentSwarmDash ? `Port 18798` : 'Stopped'
                },
                {
                    name: 'Cannon Celebration',
                    running: cannonService,
                    detail: cannonService ? `Port 18801` : 'Stopped'
                },
                {
                    name: 'Context Manager',
                    running: contextManager,
                    detail: contextManager ? `Port 18800` : 'Stopped'
                },
                {
                    name: 'Command Hub API',
                    running: commandHubAPI,
                    detail: commandHubAPI ? `Port 3001 (Backend API)` : 'Stopped',
                    link: 'http://openclaw-hub:3001/api/health'
                },
                {
                    name: 'Jobs Dashboard',
                    running: jobsApp,
                    detail: jobsApp ? `Port 3003` : 'Stopped',
                    link: 'http://openclaw-hub:3003'
                },
                {
                    name: 'Gmail Inbox Check',
                    running: await isGmailEnabled(),
                    detail: (await isGmailEnabled()) ? 'Every 10 minutes' : 'Disabled',
                    controllable: true,
                    cronJobId: '3956a4f1-f07b-4ce6-869d-5d69664debb2'
                }
            ],
            apiKeys: [
                config.env?.ANTHROPIC_API_KEY ? 'Anthropic' : null,
                config.env?.OPENAI_API_KEY ? 'OpenAI' : null,
                config.env?.NVIDIA_API_KEY ? 'NVIDIA' : null,
                config.tools?.web?.search?.apiKey ? 'Brave Search' : null
            ].filter(Boolean),
            projects: [
                {
                    name: 'Job Search Tracker',
                    description: '11 companies tracked, 3 excited about',
                    url: 'http://127.0.0.1:18791',
                    icon: '💼'
                },
                {
                    name: 'NYC Raves',
                    description: 'SQLite-powered • Week-based views • 38 events',
                    url: 'http://127.0.0.1:3004',
                    icon: '🎧'
                },
                {
                    name: 'To-Do Studio',
                    description: 'Tagged tasks • Cached backlog • Top tags view',
                    url: 'http://127.0.0.1:3000',
                    icon: '📋'
                },
                {
                    name: 'Token Usage Tracker',
                    description: 'Real-time token monitoring with charts',
                    url: 'http://127.0.0.1:18794',
                    icon: '🪙'
                },
                {
                    name: 'Mission Control',
                    description: 'System status and command hub',
                    url: 'http://127.0.0.1:18795',
                    icon: '🎛️'
                },
                {
                    name: 'Activity Hub',
                    description: 'Track all agent activity and sessions',
                    url: 'http://127.0.0.1:18796',
                    icon: '📊'
                },
                {
                    name: 'Agent Swarm Dashboard',
                    description: '4 active projects, agent orchestration',
                    url: 'http://127.0.0.1:18798',
                    icon: '🤖'
                },
                {
                    name: 'MonoClaw Dashboard',
                    description: '19 active projects, quick launch buttons',
                    url: 'http://127.0.0.1:18802',
                    icon: '🦞'
                },
                {
                    name: 'Vision Controller',
                    description: 'Real-time hand gesture recognition with WebSocket',
                    url: 'http://127.0.0.1:18799',
                    icon: '👋'
                },
                {
                    name: 'Skill Builder',
                    description: 'Auto-discover services, generate documentation',
                    url: 'http://127.0.0.1:18803',
                    icon: '🔧'
                },
                {
                    name: 'Cannon Celebration',
                    description: 'Fire celebratory cannon with confetti and sound',
                    url: 'http://127.0.0.1:18801',
                    icon: '🎉'
                },
                {
                    name: 'Context Manager',
                    description: 'Session bloat reports and safe prune controls',
                    url: 'http://127.0.0.1:18800',
                    icon: '📝'
                },
                {
                    name: 'Docker Agent System',
                    description: 'Container-based agent runtime with WebSocket API',
                    url: 'http://127.0.0.1:9092',
                    icon: '🐳'
                }
            ],
            cron: cronJobs,
            pressure,
            codeStats,
            warnings: [
                'State dir readable by others (chmod 700 recommended)',
                'Reverse proxy headers not trusted (gateway.trustedProxies empty)'
            ]
        };
        
        // Cache the result
        systemDataCache = data;
        systemDataCacheTime = Date.now();
        return data;
    } catch (error) {
        console.error('Error gathering system data:', error);
        return { error: error.message };
    }
}

async function checkFirecrawl() {
    try {
        const configPath = path.join(process.env.HOME, '.openclaw/openclaw.json');
        const cfg = JSON.parse(fs.readFileSync(configPath, 'utf-8'));
        const key = cfg?.env?.FIRECRAWL_API_KEY || process.env.FIRECRAWL_API_KEY || '';
        if (!key) return { online: false, reason: 'no key' };
        const resp = await fetch('https://api.firecrawl.dev/v1/scrape', {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${key}`, 'Content-Type': 'application/json' },
            body: JSON.stringify({ url: 'https://example.com', formats: ['markdown'] }),
            signal: AbortSignal.timeout(5000)
        });
        return { online: resp.status !== 401 && resp.status !== 403, status: resp.status, key: key.slice(0, 12) + '...' };
    } catch(e) {
        return { online: false, reason: e.message };
    }
}

async function checkPort(port) {
    try {
        const response = await fetch(`http://localhost:${port}`, { signal: AbortSignal.timeout(300) });
        return true;
    } catch {
        return false;
    }
}

async function checkLaunchAgent(name) {
    try {
        const { stdout } = await execPromise(`launchctl list | grep ${name}`);
        const parts = stdout.trim().split(/\s+/);
        return {
            running: true,
            pid: parseInt(parts[0])
        };
    } catch {
        return { running: false, pid: null };
    }
}

async function checkVoiceServerHealth() {
    try {
        // Use the health check we already have in /api/health-check
        const response = await fetch('http://127.0.0.1:18790/health', { signal: AbortSignal.timeout(2000) });
        if (!response.ok) return 'down';
        const data = await response.json();
        return data.ok ? 'healthy' : 'down';
    } catch (err) {
        console.error('Voice server health check failed:', err.message);
        return 'down';
    }
}

async function getCronJobs() {
    try {
        const { stdout } = await Promise.race([
            execPromise('openclaw cron list --json'),
            new Promise((_, reject) => setTimeout(() => reject(new Error('cron list timeout')), 5000))
        ]);
        const cronData = JSON.parse(stdout);
        
        // Map to simplified format with status
        return cronData.jobs.map(job => {
            const status = job.state?.lastStatus || 'unknown';
            const consecutiveErrors = job.state?.consecutiveErrors || 0;
            const lastRunAtMs = job.state?.lastRunAtMs;
            
            let scheduleText = '';
            if (job.schedule.kind === 'cron') {
                scheduleText = job.schedule.expr;
            } else if (job.schedule.kind === 'every') {
                const mins = job.schedule.everyMs / 60000;
                scheduleText = mins < 60 ? `Every ${mins}m` : `Every ${mins/60}h`;
            }
            
            let nextRunText = 'Never run';
            if (lastRunAtMs) {
                const ago = Date.now() - lastRunAtMs;
                if (ago < 60000) nextRunText = 'Just now';
                else if (ago < 3600000) nextRunText = `${Math.floor(ago/60000)}m ago`;
                else if (ago < 86400000) nextRunText = `${Math.floor(ago/3600000)}h ago`;
                else nextRunText = `${Math.floor(ago/86400000)}d ago`;
            }
            
            return {
                name: job.name,
                schedule: scheduleText,
                nextRun: nextRunText,
                enabled: job.enabled,
                status: status,
                consecutiveErrors: consecutiveErrors,
                lastError: job.state?.lastError || null
            };
        });
    } catch (error) {
        console.error('Failed to get cron jobs:', error);
        return [];
    }
}

async function parseOpenClawStatus() {
    // Check cache first
    const now = Date.now();
    if (statusCache && (now - statusCacheTime) < STATUS_CACHE_TTL) {
        return statusCache;
    }
    
    try {
        // Add timeout to openclaw status command (max 2 seconds)
        const { stdout } = await Promise.race([
            execPromise('openclaw status'),
            new Promise((_, reject) => setTimeout(() => reject(new Error('openclaw status timeout')), 2000))
        ]);
        
        // Parse session tokens
        const tokenMatch = stdout.match(/(\d+k)\/(\d+k)\s+\((\d+)%\)/);
        const sessionsMatch = stdout.match(/Sessions.*?(\d+)\s+active/s);
        const telegramMatch = stdout.match(/accounts\s+(\d+)\/(\d+)/);
        
        const result = {
            tokensUsed: tokenMatch ? tokenMatch[1] : '93k',
            tokensTotal: tokenMatch ? tokenMatch[2] : '1000k',
            usagePercent: tokenMatch ? parseInt(tokenMatch[3]) : 9,
            sessions: sessionsMatch ? parseInt(sessionsMatch[1]) : 1,
            telegramAccounts: telegramMatch ? parseInt(telegramMatch[1]) : 1,
            lastActivity: '1m ago',
            contextWindow: '195k'
        };
        
        // Cache the result
        statusCache = result;
        statusCacheTime = Date.now();
        return result;
    } catch (error) {
        console.error('Failed to parse openclaw status:', error.message);
        // Return cached data if available, otherwise defaults
        if (statusCache) return statusCache;
        
        const fallback = {
            tokensUsed: '93k',
            tokensTotal: '1000k',
            usagePercent: 9,
            sessions: 1,
            telegramAccounts: 1,
            lastActivity: '1m ago',
            contextWindow: '195k'
        };
        
        // Cache the fallback so we don't keep timing out
        statusCache = fallback;
        statusCacheTime = Date.now();
        
        return fallback;
    }
}

async function setModel(model) {
    try {
        const configPath = path.join(process.env.HOME, '.openclaw/openclaw.json');
        const config = JSON.parse(fs.readFileSync(configPath, 'utf-8'));
        
        // Update the model
        config.agents.defaults.model = config.agents.defaults.model || {};
        config.agents.defaults.model.primary = model;
        
        // Write back
        fs.writeFileSync(configPath, JSON.stringify(config, null, 2));
        
        // Restart gateway to apply
        await execPromise('openclaw gateway restart');
        
        return { success: true };
    } catch (error) {
        return { success: false, error: error.message };
    }
}

async function getCodeStats() {
    try {
        const workspacePath = path.join(process.env.HOME, '.openclaw/workspace');
        
        // Get today's date boundaries
        const now = new Date();
        const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).toISOString();
        
        // Get week start (7 days ago, simpler and more intuitive)
        const weekStart = new Date(now);
        weekStart.setDate(now.getDate() - 7);
        weekStart.setHours(0, 0, 0, 0);
        const weekStartISO = weekStart.toISOString();
        
        // Get month start
        const monthStart = new Date(now.getFullYear(), now.getMonth(), 1).toISOString();
        
        // Git command to get stats with --numstat (shows insertions/deletions per file)
        const getStats = async (since) => {
            try {
                const { stdout } = await execPromise(
                    `cd "${workspacePath}" && git log --since="${since}" --numstat --pretty=format:"" --no-merges`,
                    { maxBuffer: 10 * 1024 * 1024 }
                );
                
                let insertions = 0;
                let deletions = 0;
                
                // Exclude patterns for non-code files
                const excludePatterns = [
                    /package-lock\.json$/,
                    /node_modules\//,
                    /\.db$/,
                    /yarn\.lock$/,
                    /pnpm-lock\.yaml$/,
                    /\.min\.js$/,
                    /\.min\.css$/,
                    /\.map$/,
                    /\.png$/,
                    /\.jpg$/,
                    /\.jpeg$/,
                    /\.gif$/,
                    /\.svg$/,
                    /\.ico$/,
                    /\.woff/,
                    /\.ttf$/,
                    /\.eot$/,
                    /dist\//,
                    /build\//,
                    /\.next\//,
                    /coverage\//
                ];
                
                // Parse numstat output (format: insertions\tdeletions\tfilename)
                const lines = stdout.split('\n').filter(line => line.trim());
                for (const line of lines) {
                    const parts = line.split('\t');
                    if (parts.length >= 3) {
                        const filename = parts[2];
                        
                        // Skip if matches exclude patterns
                        if (excludePatterns.some(pattern => pattern.test(filename))) {
                            continue;
                        }
                        
                        // Skip binary files (show as -)
                        if (parts[0] === '-' || parts[1] === '-') {
                            continue;
                        }
                        
                        const ins = parseInt(parts[0]) || 0;
                        const dels = parseInt(parts[1]) || 0;
                        insertions += ins;
                        deletions += dels;
                    }
                }
                
                return { insertions, deletions, net: insertions - deletions };
            } catch (error) {
                console.error('Git stats error:', error.message);
                return { insertions: 0, deletions: 0, net: 0 };
            }
        };
        
        const [today, thisWeek, thisMonth] = await Promise.all([
            getStats(todayStart),
            getStats(weekStartISO),
            getStats(monthStart)
        ]);
        
        return {
            today,
            week: thisWeek,
            month: thisMonth
        };
    } catch (error) {
        console.error('Failed to get code stats:', error.message);
        return {
            today: { insertions: 0, deletions: 0, net: 0 },
            week: { insertions: 0, deletions: 0, net: 0 },
            month: { insertions: 0, deletions: 0, net: 0 }
        };
    }
}

function readRequestBody(req) {
    return new Promise((resolve, reject) => {
        let body = '';
        req.on('data', chunk => body += chunk);
        req.on('end', () => resolve(body));
        req.on('error', reject);
    });
}

const server = http.createServer(async (req, res) => {
    // Enable CORS
    res.setHeader('Access-Control-Allow-Origin', '*');
    res.setHeader('Access-Control-Allow-Methods', 'GET, POST');
    res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
    // Never let phones/Safari cache the hub or its data (stale error responses were sticking)
    res.setHeader('Cache-Control', 'no-store, no-cache, must-revalidate');

    if (req.method === 'OPTIONS') {
        res.writeHead(200);
        res.end();
        return;
    }
    
    if (req.url.startsWith('/data')) {
        const data = await getSystemData();
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify(data));
    } else if (req.url === '/set-model' && req.method === 'POST') {
        const body = await readRequestBody(req);
        try {
            const { model } = JSON.parse(body);
            const result = await setModel(model);
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify(result));
        } catch (error) {
            res.writeHead(400, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ success: false, error: error.message }));
        }
    } else if (req.url === '/api/open-finder' && req.method === 'POST') {
        let body = '';
        req.on('data', chunk => body += chunk);
        req.on('end', async () => {
            try {
                const { path: dirPath } = JSON.parse(body);
                await execPromise(`open "${dirPath}"`);
                res.writeHead(200, { 'Content-Type': 'application/json' });
                res.end(JSON.stringify({ success: true }));
            } catch (error) {
                res.writeHead(500, { 'Content-Type': 'application/json' });
                res.end(JSON.stringify({ success: false, error: error.message }));
            }
        });
    } else if (req.url === '/api/open-terminal' && req.method === 'POST') {
        try {
            // Open Terminal with openclaw status
            await execPromise(`osascript -e 'tell application "Terminal" to do script "openclaw status"'`);
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ success: true }));
        } catch (error) {
            res.writeHead(500, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ success: false, error: error.message }));
        }
    } else if (req.url === '/api/openclaw-status' && req.method === 'GET') {
        try {
            const { stdout } = await execPromise('openclaw status');
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ success: true, output: stdout }));
        } catch (error) {
            res.writeHead(500, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ success: false, error: error.message, output: error.stdout || '' }));
        }
    } else if (req.url === '/api/open-vscode' && req.method === 'POST') {
        let body = '';
        req.on('data', chunk => body += chunk);
        req.on('end', async () => {
            try {
                const { path: filePath } = JSON.parse(body);
                await execPromise(`code "${filePath}"`);
                res.writeHead(200, { 'Content-Type': 'application/json' });
                res.end(JSON.stringify({ success: true }));
            } catch (error) {
                res.writeHead(500, { 'Content-Type': 'application/json' });
                res.end(JSON.stringify({ success: false, error: error.message }));
            }
        });
    } else if (req.url === '/api/health-check' && req.method === 'GET') {
        // Check health of all services
        const services = {
            'gateway': 18789,
            'voice-server': 18790,
            'job-tracker': 18791,
            'raves': 18793,
            'token-tracker': 18794,
            'mission-control': 18795
        };
        
        const health = {};
        for (const [name, port] of Object.entries(services)) {
            try {
                const response = await fetch(`http://localhost:${port}`, { signal: AbortSignal.timeout(2000) });
                health[name] = { online: true, port };
            } catch {
                health[name] = { online: false, port };
            }
        }
        
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify(health));
    } else if (req.url === '/api/cron' && req.method === 'GET') {
        try {
            const { stdout } = await execPromise('openclaw cron list --json');
            const cronData = JSON.parse(stdout);
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify(cronData));
        } catch (error) {
            res.writeHead(500, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ error: error.message, jobs: [] }));
        }
    } else if (req.url === '/api/cron-calendar' && req.method === 'GET') {
        try {
            const runsDir = path.join(process.env.HOME, '.openclaw/cron/runs');
            const mediaDir = path.join(process.env.HOME, '.openclaw/media');
            const result = {};
            // Get full job state from cron list (with timeout)
            let cronData = { jobs: [] };
            try {
                const { stdout } = await execPromise('openclaw cron list --json');
                cronData = JSON.parse(stdout);
            } catch (e) { console.error('cron list failed:', e.message); }

            if (fs.existsSync(runsDir)) {
                const files = fs.readdirSync(runsDir).filter(f => f.endsWith('.jsonl'));
                for (const f of files) {
                    const jobId = f.replace('.jsonl', '');
                    const content = fs.readFileSync(path.join(runsDir, f), 'utf-8');
                    const lines = content.split('\n').filter(l => l.trim());
                    // Load per-run full-text reports if they exist
                    const reportsDir = path.join(path.dirname(runsDir), 'reports', jobId);
                    const reportIndex = {};
                    if (fs.existsSync(reportsDir)) {
                        for (const rf of fs.readdirSync(reportsDir)) {
                            if (rf.endsWith('.txt')) {
                                const ts = rf.replace('.txt', '');
                                try {
                                    reportIndex[ts] = fs.readFileSync(path.join(reportsDir, rf), 'utf-8').trim();
                                } catch {}
                            }
                        }
                    }

                    const runs = [];
                    for (const line of lines) {
                        try {
                            const d = JSON.parse(line);
                            const ts = d.ts || d.runAtMs;
                            const fullText = reportIndex[String(ts)] || null;
                            runs.push({
                                ts,
                                status: d.status,
                                delivered: d.delivered,
                                durationMs: d.durationMs,
                                error: d.error,
                                summary: d.summary,
                                fullText // null if no report file, string if saved
                            });
                        } catch {}
                    }
                    const job = cronData.jobs?.find(j => j.id === jobId) || {};
                    const name = job.name || jobId.slice(0, 8);
                    const state = job.state || {};

                    // Look for matching artifacts in media dir (mp3/txt files matching job name slug)
                    const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
                    const artifacts = { text: null, audio: null, lastSummary: null };
                    // Common pattern: <slug>.txt, <slug>.mp3, <slug>-tts.txt
                    const candidateNames = [
                        `${slug}.txt`, `${slug}.mp3`,
                        `${slug}-tts.txt`, `${slug}-briefing.txt`, `${slug}-briefing.mp3`,
                        `${slug}-report.txt`, `${slug}-report.mp3`
                    ];
                    try {
                        if (fs.existsSync(mediaDir)) {
                            for (const cn of candidateNames) {
                                const full = path.join(mediaDir, cn);
                                if (fs.existsSync(full)) {
                                    const stat = fs.statSync(full);
                                    if (cn.endsWith('.mp3')) artifacts.audio = { name: cn, size: stat.size, mtime: stat.mtimeMs };
                                    else if (!artifacts.text) artifacts.text = { name: cn, size: stat.size, mtime: stat.mtimeMs };
                                }
                            }
                            // Also scan for any file containing the slug in name
                            const allFiles = fs.readdirSync(mediaDir);
                            for (const fn of allFiles) {
                                const lower = fn.toLowerCase();
                                if (lower.includes(slug) && !artifacts.text && !artifacts.audio) {
                                    const full = path.join(mediaDir, fn);
                                    const stat = fs.statSync(full);
                                    if (lower.endsWith('.mp3')) artifacts.audio = { name: fn, size: stat.size, mtime: stat.mtimeMs };
                                    else if (lower.endsWith('.txt')) artifacts.text = { name: fn, size: stat.size, mtime: stat.mtimeMs };
                                }
                            }
                        }
                    } catch (e) { console.error('artifact scan failed:', e.message); }

                    // Get last summary from runs
                    for (let i = runs.length - 1; i >= 0; i--) {
                        if (runs[i].summary) {
                            artifacts.lastSummary = runs[i].summary;
                            break;
                        }
                    }

                    result[jobId] = {
                        id: jobId,
                        name,
                        schedule: job.schedule,
                        model: job.model,
                        enabled: job.enabled !== false,
                        sessionTarget: job.sessionTarget,
                        consecutiveErrors: state.consecutiveErrors || 0,
                        nextRunAtMs: state.nextRunAtMs,
                        lastRunAtMs: state.lastRunAtMs,
                        lastRunStatus: state.lastRunStatus,
                        lastError: state.lastError,
                        lastErrorReason: state.lastErrorReason,
                        lastDeliveryError: state.lastDeliveryError,
                        artifacts,
                        runs
                    };
                }
            }
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify(result));
        } catch (error) {
            res.writeHead(500, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ error: error.message }));
        }
    // ===================== REVERSE PROXY =====================
    // /proxy/:port/... — proxies to localhost:port for Tailscale access
    } else if (req.url.startsWith('/proxy/')) {
        const parts = req.url.slice(7).split('/'); // strip '/proxy/'
        const port = parseInt(parts[0]);
        const upstreamPath = '/' + parts.slice(1).join('/') + (req.url.includes('?') ? '?' + req.url.split('?')[1] : '');
        if (!port || port < 1024 || port > 65535) { res.writeHead(400); res.end('invalid port'); return; }
        const upstreamReq = http.request(
            { hostname: '127.0.0.1', port, path: upstreamPath || '/', method: req.method, headers: { ...req.headers, host: `127.0.0.1:${port}` } },
            upstreamRes => {
                res.writeHead(upstreamRes.statusCode, { ...upstreamRes.headers, 'Access-Control-Allow-Origin': '*' });
                upstreamRes.pipe(res);
            }
        );
        upstreamReq.on('error', e => { res.writeHead(502); res.end(`Upstream error: ${e.message}`); });
        req.pipe(upstreamReq);

    // ===================== FIRECRAWL PROXY =====================
    } else if (req.url === '/api/firecrawl/status' && req.method === 'GET') {
        const status = await checkFirecrawl();
        res.writeHead(200, { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' });
        res.end(JSON.stringify(status));

    } else if (req.url.startsWith('/api/firecrawl/log') && req.method === 'GET') {
        // Return call log from Postgres — supports ?limit=N&action=X&search=Y
        const qp = new URLSearchParams(req.url.includes('?') ? req.url.split('?')[1] : '');
        const limit = Math.min(parseInt(qp.get('limit') || '200'), 1000);
        const action = qp.get('action') || '';
        const search = qp.get('search') || '';
        try {
            let query = 'SELECT id, ts, action, status, duration_ms AS "durationMs", success, result_count AS "resultCount", source, input FROM fc_calls WHERE 1=1';
            const params = [];
            if (action) { params.push(action); query += ` AND action = $${params.length}`; }
            if (search) { params.push(`%${search}%`); query += ` AND input::text ILIKE $${params.length}`; }
            query += ` ORDER BY ts DESC LIMIT ${limit}`;
            const result = await pgPool.query(query, params);
            const rows = result.rows.map(r => ({
                ts: Number(r.ts), action: r.action, status: r.status,
                durationMs: r.durationMs, success: r.success,
                resultCount: r.resultCount, source: r.source, input: r.input
            }));
            res.writeHead(200, { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' });
            res.end(JSON.stringify(rows));
        } catch(e) { console.error('[pg] log fetch:', e.message); res.writeHead(500); res.end(JSON.stringify({ error: e.message })); }

    } else if (req.url === '/api/firecrawl/log' && req.method === 'DELETE') {
        // Clear log
        try {
            await pgPool.query('TRUNCATE fc_calls RESTART IDENTITY');
            res.writeHead(200); res.end(JSON.stringify({ ok: true }));
        } catch(e) { res.writeHead(500); res.end(JSON.stringify({ error: e.message })); }

    } else if (req.url.match(/^\/api\/firecrawl\/crawl\/[\w-]+$/) && req.method === 'GET') {
        // Check async crawl job status
        const jobId = req.url.split('/').pop();
        try {
            const configPath = path.join(process.env.HOME, '.openclaw/openclaw.json');
            const cfg = JSON.parse(fs.readFileSync(configPath, 'utf-8'));
            const key = cfg?.env?.FIRECRAWL_API_KEY || process.env.FIRECRAWL_API_KEY || '';
            const fcResp = await fetch(`https://api.firecrawl.dev/v1/crawl/${jobId}`, {
                headers: { 'Authorization': `Bearer ${key}` },
                signal: AbortSignal.timeout(10000)
            });
            const fcData = await fcResp.json();
            res.writeHead(fcResp.status, { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' });
            res.end(JSON.stringify(fcData));
        } catch(e) { res.writeHead(500); res.end(JSON.stringify({ error: e.message })); }

    } else if (req.url.startsWith('/api/firecrawl/') && (req.method === 'POST' || req.method === 'GET')) {
        const action = req.url.replace('/api/firecrawl/', ''); // search | scrape | extract | crawl
        let body = '';
        req.on('data', d => body += d);
        req.on('end', async () => {
            try {
                const configPath = path.join(process.env.HOME, '.openclaw/openclaw.json');
                const cfg = JSON.parse(fs.readFileSync(configPath, 'utf-8'));
                const key = cfg?.env?.FIRECRAWL_API_KEY || process.env.FIRECRAWL_API_KEY || '';
                if (!key) { res.writeHead(503); res.end(JSON.stringify({ error: 'No Firecrawl API key configured' })); return; }

                const payload = body ? JSON.parse(body) : {};
                const fcUrl = `https://api.firecrawl.dev/v1/${action}`;
                const startMs = Date.now();
                const fcResp = await fetch(fcUrl, {
                    method: 'POST',
                    headers: { 'Authorization': `Bearer ${key}`, 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload),
                    signal: AbortSignal.timeout(30000)
                });
                const fcData = await fcResp.json();
                const durationMs = Date.now() - startMs;

                // Write to Postgres
                const logEntry = {
                    ts: Date.now(),
                    action,
                    status: fcResp.status,
                    durationMs,
                    input: action === 'search' ? { query: payload.query, limit: payload.limit }
                         : action === 'scrape' ? { url: payload.url, formats: payload.formats }
                         : action === 'extract' ? { urls: payload.urls, prompt: payload.prompt }
                         : action === 'crawl' ? { url: payload.url, prompt: payload.prompt }
                         : payload,
                    resultCount: fcData?.data?.web?.length ?? fcData?.results?.length ?? (fcData?.success ? 1 : 0),
                    success: fcResp.status < 400,
                    source: req.headers['x-source'] || (req.headers.referer || '').includes('firecrawl') ? 'dashboard' : 'api'
                };
                pgPool.query(
                    'INSERT INTO fc_calls (ts, action, status, duration_ms, success, result_count, source, input) VALUES ($1,$2,$3,$4,$5,$6,$7,$8)',
                    [logEntry.ts, logEntry.action, logEntry.status, logEntry.durationMs, logEntry.success, logEntry.resultCount, logEntry.source, JSON.stringify(logEntry.input)]
                ).catch(e => console.error('[pg] insert:', e.message));

                res.writeHead(fcResp.status, { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' });
                res.end(JSON.stringify(fcData));
            } catch(e) {
                res.writeHead(500, { 'Content-Type': 'application/json' });
                res.end(JSON.stringify({ error: e.message }));
            }
        });

    // Serve firecrawl.html at /firecrawl
    } else if (req.url === '/firecrawl' || req.url === '/firecrawl.html') {
        const filePath = path.join(__dirname, 'firecrawl.html');
        try {
            const content = fs.readFileSync(filePath);
            res.writeHead(200, { 'Content-Type': 'text/html' });
            res.end(content);
        } catch(e) { res.writeHead(404); res.end('Not found'); }

    } else if (req.url.startsWith('/api/cron-report') && req.method === 'POST') {
        // Save a full run report: { jobId, ts, text }
        let body = '';
        req.on('data', d => body += d);
        req.on('end', () => {
            try {
                const { jobId, ts, text } = JSON.parse(body);
                if (!jobId || !ts || !text) { res.writeHead(400); res.end(JSON.stringify({ error: 'jobId, ts, text required' })); return; }
                const dir = path.join(process.env.HOME, '.openclaw/cron/reports', jobId);
                fs.mkdirSync(dir, { recursive: true });
                fs.writeFileSync(path.join(dir, `${ts}.txt`), text, 'utf-8');
                res.writeHead(200, { 'Content-Type': 'application/json' });
                res.end(JSON.stringify({ ok: true, saved: `${jobId}/${ts}.txt` }));
            } catch(e) { res.writeHead(500); res.end(JSON.stringify({ error: e.message })); }
        });
    } else if (req.url.startsWith('/api/cron-report/') && req.method === 'GET') {
        // Fetch a full run report: /api/cron-report/<jobId>/<ts>
        try {
            const parts = req.url.replace('/api/cron-report/', '').split('/');
            const jobId = parts[0]; const ts = parts[1];
            if (!jobId || !ts) { res.writeHead(400); res.end('bad request'); return; }
            const filePath = path.join(process.env.HOME, '.openclaw/cron/reports', jobId, `${ts}.txt`);
            if (!fs.existsSync(filePath)) { res.writeHead(404); res.end('not found'); return; }
            const text = fs.readFileSync(filePath, 'utf-8');
            res.writeHead(200, { 'Content-Type': 'text/plain; charset=utf-8', 'Access-Control-Allow-Origin': '*' });
            res.end(text);
        } catch(e) { res.writeHead(500); res.end(e.message); }
    } else if (req.url.startsWith('/api/tts') && (req.method === 'POST' || req.method === 'GET')) {
        // Proxy TTS endpoints to voice server — avoids CORS issues from browser
        const voicePath = req.url.replace('/api/tts', ''); // /speak → /speak, /stop → /stop, /status → /status
        if (req.method === 'GET') {
            const voiceReq = http.request({ hostname: '127.0.0.1', port: 18790, path: voicePath, method: 'GET' }, voiceRes => {
                let rBody = ''; voiceRes.on('data', d => rBody += d);
                voiceRes.on('end', () => { res.writeHead(voiceRes.statusCode, { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' }); res.end(rBody); });
            });
            voiceReq.on('error', e => { res.writeHead(502); res.end(JSON.stringify({ error: e.message })); });
            voiceReq.end();
        } else {
            let body = '';
            req.on('data', d => body += d);
            req.on('end', () => {
                try {
                    const payload = body ? JSON.parse(body) : {};
                    const outBody = voicePath === '/speak'
                        ? JSON.stringify({ text: payload.text, immediate: true })
                        : (body || '{}'); // pass full body through for /speak-file, /stop, etc.
                    const voiceReq = http.request({
                        hostname: '127.0.0.1', port: 18790, path: voicePath, method: 'POST',
                        headers: { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(outBody) }
                    }, voiceRes => {
                        // For speak-file, stream binary audio back (not JSON)
                        const ct = voiceRes.headers['content-type'] || 'application/json';
                        res.writeHead(voiceRes.statusCode, { 'Content-Type': ct, 'Access-Control-Allow-Origin': '*', 'Accept-Ranges': 'bytes' });
                        voiceRes.pipe(res);
                    });
                    voiceReq.on('error', e => { res.writeHead(502); res.end(JSON.stringify({ error: e.message })); });
                    voiceReq.end(outBody);
                } catch(e) { res.writeHead(400); res.end(JSON.stringify({ error: 'bad request' })); }
            });
        }
    } else if (req.url.startsWith('/api/cron-artifact/') && req.method === 'GET') {
        // Serve cron artifact files securely (only from ~/.openclaw/media/)
        try {
            const filename = decodeURIComponent(req.url.replace('/api/cron-artifact/', ''));
            // Security: reject path traversal
            if (filename.includes('..') || filename.includes('/') || filename.includes('\\')) {
                res.writeHead(400); res.end('Invalid filename'); return;
            }
            const full = path.join(process.env.HOME, '.openclaw/media', filename);
            const resolved = path.resolve(full);
            const allowedDir = path.resolve(path.join(process.env.HOME, '.openclaw/media'));
            if (!resolved.startsWith(allowedDir + path.sep) && resolved !== allowedDir) {
                res.writeHead(403); res.end('Forbidden'); return;
            }
            if (!fs.existsSync(resolved)) {
                res.writeHead(404); res.end('Not found'); return;
            }
            const ext = path.extname(resolved).toLowerCase();
            const mimeMap = { '.mp3': 'audio/mpeg', '.txt': 'text/plain', '.json': 'application/json', '.md': 'text/markdown' };
            const contentType = mimeMap[ext] || 'application/octet-stream';
            const stat = fs.statSync(resolved);
            res.writeHead(200, {
                'Content-Type': contentType,
                'Content-Length': stat.size,
                'Content-Disposition': ext === '.mp3' ? `inline; filename="${filename}"` : 'inline'
            });
            fs.createReadStream(resolved).pipe(res);
        } catch (error) {
            res.writeHead(500, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ error: error.message }));
        }
    } else if (req.url === '/api/foreman' && req.method === 'GET') {
        // Combined foreman doctor state: heartbeat + verdicts + jobs
        try {
            const foremanDir = '/root/MonoClaw/foreman/data';
            const readJson = (name) => {
                try {
                    const fp = path.join(foremanDir, name);
                    if (!fs.existsSync(fp)) return {};
                    return JSON.parse(fs.readFileSync(fp, 'utf-8'));
                } catch (e) { return {}; }
            };
            const payload = {
                heartbeat: readJson('heartbeat.json'),
                verdicts: readJson('verdicts.json'),
                jobs: readJson('jobs.json'),
                ts: Date.now()
            };
            res.writeHead(200, { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' });
            res.end(JSON.stringify(payload));
        } catch (error) {
            res.writeHead(500, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ error: error.message }));
        }
    } else if (req.url.startsWith('/api/foreman/evidence') && req.method === 'GET') {
        // Securely serve an evidence image from /root/MonoClaw/foreman/data/evidence/
        try {
            const url = new URL(req.url, `http://${req.headers.host}`);
            const f = url.searchParams.get('f') || '';
            // Security: reject traversal and absolute paths outright
            if (!f || f.includes('..') || f.startsWith('/') || f.startsWith('\\')) {
                res.writeHead(400); res.end('Invalid file'); return;
            }
            const evidenceDir = path.resolve('/root/MonoClaw/foreman/data/evidence');
            const resolved = path.resolve(path.join(evidenceDir, f));
            // Resolved path must stay under the evidence dir
            if (resolved !== evidenceDir && !resolved.startsWith(evidenceDir + path.sep)) {
                res.writeHead(403); res.end('Forbidden'); return;
            }
            if (!fs.existsSync(resolved) || !fs.statSync(resolved).isFile()) {
                res.writeHead(404); res.end('Not found'); return;
            }
            const ext = path.extname(resolved).toLowerCase();
            const mimeMap = { '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'image/gif', '.webp': 'image/webp', '.bmp': 'image/bmp', '.svg': 'image/svg+xml' };
            const contentType = mimeMap[ext] || 'application/octet-stream';
            const stat = fs.statSync(resolved);
            res.writeHead(200, { 'Content-Type': contentType, 'Content-Length': stat.size, 'Cache-Control': 'max-age=60' });
            fs.createReadStream(resolved).pipe(res);
        } catch (error) {
            res.writeHead(500, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ error: error.message }));
        }
    } else if (req.url === '/jobs' || req.url === '/jobs.html') {
        try {
            const html = fs.readFileSync(path.join(__dirname, 'jobs.html'), 'utf-8');
            res.writeHead(200, { 'Content-Type': 'text/html' });
            res.end(html);
        } catch(e) { res.writeHead(404); res.end('Not found'); }
    } else if (req.url === '/wall' || req.url === '/wall.html' || req.url === '/multi' || req.url === '/multi-view') {
        try {
            const html = fs.readFileSync(path.join(__dirname, 'wall.html'), 'utf-8');
            res.writeHead(200, { 'Content-Type': 'text/html' });
            res.end(html);
        } catch(e) { res.writeHead(404); res.end('Not found'); }
    } else if (req.url === '/system' || req.url === '/overview') {
        // System Overview page (index.html served directly; default '/' still redirects to /cron)
        try {
            const html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf-8');
            res.writeHead(200, { 'Content-Type': 'text/html' });
            res.end(html);
        } catch(e) { res.writeHead(404); res.end('Not found'); }
    } else if (req.url === '/cron-calendar.html') {
        // Legacy calendar route - redirect to unified /cron page
        res.writeHead(302, { 'Location': '/cron' });
        res.end();
    } else if (req.url === '/api/sessions' && req.method === 'GET') {
        try {
            const { stdout } = await execPromise('openclaw sessions list --json');
            const sessions = JSON.parse(stdout);
            
            // Enrich sessions with labels from sessions.json (openclaw CLI doesn't return them)
            try {
                const sessionsJsonPath = path.join(process.env.HOME, '.openclaw/agents/main/sessions/sessions.json');
                const sessionsData = JSON.parse(fs.readFileSync(sessionsJsonPath, 'utf-8'));
                
                // Map labels by session key
                const labelMap = {};
                for (const [key, session] of Object.entries(sessionsData)) {
                    if (session.label) {
                        labelMap[key] = session.label;
                    }
                }
                
                // Apply labels to sessions list
                if (sessions.sessions) {
                    sessions.sessions = sessions.sessions.map(s => ({
                        ...s,
                        label: labelMap[s.key] || s.label
                    }));
                }
            } catch (labelError) {
                console.error('Failed to load session labels:', labelError.message);
            }
            
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ success: true, sessions }));
        } catch (error) {
            res.writeHead(500, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ success: false, error: error.message }));
        }
    } else if (req.url.startsWith('/api/sessions/history') && req.method === 'GET') {
        try {
            const url = new URL(req.url, `http://${req.headers.host}`);
            const sessionKey = url.searchParams.get('sessionKey');
            
            if (!sessionKey) {
                res.writeHead(400, { 'Content-Type': 'application/json' });
                res.end(JSON.stringify({ success: false, error: 'sessionKey required' }));
                return;
            }
            
            const { stdout } = await execPromise(`openclaw sessions history "${sessionKey}" --json --limit 50`);
            const data = JSON.parse(stdout);
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ success: true, history: data.messages || [] }));
        } catch (error) {
            res.writeHead(500, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ success: false, error: error.message }));
        }
    } else if (req.url === '/api/code-stats' && req.method === 'GET') {
        try {
            const stats = await getCodeStats();
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ success: true, stats }));
        } catch (error) {
            res.writeHead(500, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ success: false, error: error.message }));
        }
    } else if (req.url === '/api/toggle-gmail' && req.method === 'POST') {
        let body = '';
        req.on('data', chunk => body += chunk);
        req.on('end', async () => {
            try {
                const { enabled } = JSON.parse(body);
                const result = await toggleGmail(enabled);
                res.writeHead(200, { 'Content-Type': 'application/json' });
                res.end(JSON.stringify(result));
            } catch (error) {
                res.writeHead(500, { 'Content-Type': 'application/json' });
                res.end(JSON.stringify({ success: false, error: error.message }));
            }
        });
    } else if (req.url === '/command' || req.url === '/command-hub') {
        // Command hub (moved off the default route)
        const html = fs.readFileSync(path.join(__dirname, 'hub.html'), 'utf-8');
        res.writeHead(200, { 'Content-Type': 'text/html' });
        res.end(html);
    } else if (req.url === '/cron' || req.url === '/cron-dashboard.html') {
        const html = fs.readFileSync(path.join(__dirname, 'cron-dashboard.html'), 'utf-8');
        res.writeHead(200, { 'Content-Type': 'text/html' });
        res.end(html);
    } else if (req.url === '/' || req.url === '/index.html' || req.url === '/hub' || req.url === '/hub.html') {
        // Default landing → cron jobs & reports (was the command hub)
        res.writeHead(302, { 'Location': '/cron' });
        res.end();
    } else {
        res.writeHead(404);
        res.end('Not found');
    }
});

server.listen(PORT, '127.0.0.1', () => {
    console.log(`🦞 Mission Control running at http://127.0.0.1:${PORT}`);

    // Also bind explicitly to Tailscale IP — macOS 0.0.0.0 doesn't route utun traffic
    const { execSync } = require('child_process');
    try {
        const tsIp = execSync('tailscale ip 2>/dev/null || tailscale ip 2>/dev/null', { encoding: 'utf8', env: { ...process.env, PATH: '/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin' } }).trim().split('\n')[0];
        if (tsIp && /^\d+\.\d+\.\d+\.\d+$/.test(tsIp)) {
            const tsServer = http.createServer(server.listeners('request')[0]);
            tsServer.listen(PORT, tsIp, () => {
                console.log(`🌐 Tailscale:  http://${tsIp}:${PORT}/hub`);
            });
            tsServer.on('error', e => console.log(`[Tailscale bind] ${e.message}`));
        }
    } catch(e) { console.log('[Tailscale bind] failed:', e.message); }
});
