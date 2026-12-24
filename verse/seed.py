# Seed corpus. Each: (text, author, tradition, tags)
# Traditions are the onboarding axis; tags are the "what do you want" axis.
SEED = [
 # --- stoic ---
 ("You have power over your mind — not outside events. Realize this, and you will find strength.","Marcus Aurelius","stoic","resilience,control"),
 ("We suffer more often in imagination than in reality.","Seneca","stoic","anxiety,perspective"),
 ("No man is free who is not master of himself.","Epictetus","stoic","discipline,control"),
 ("The impediment to action advances action. What stands in the way becomes the way.","Marcus Aurelius","stoic","resilience,work"),
 ("Wealth consists not in having great possessions, but in having few wants.","Epictetus","stoic","gratitude,perspective"),
 ("First say to yourself what you would be; and then do what you have to do.","Epictetus","stoic","purpose,discipline"),
 # --- christian ---
 ("I can do all things through Christ who strengthens me.","Philippians 4:13","christian","strength,faith"),
 ("Be strong and courageous. Do not be afraid; do not be discouraged.","Joshua 1:9","christian","courage,faith"),
 ("Cast all your anxiety on him because he cares for you.","1 Peter 5:7","christian","anxiety,faith"),
 ("The Lord is my shepherd; I shall not want.","Psalm 23:1","christian","peace,faith"),
 ("Let all that you do be done in love.","1 Corinthians 16:14","christian","love,relationships"),
 ("Trust in the Lord with all your heart and lean not on your own understanding.","Proverbs 3:5","christian","faith,trust"),
 # --- buddhist ---
 ("Peace comes from within. Do not seek it without.","Buddha","buddhist","peace,mindfulness"),
 ("You yourself, as much as anybody in the entire universe, deserve your love and affection.","Buddha","buddhist","self-worth,love"),
 ("Do not dwell in the past, do not dream of the future, concentrate the mind on the present moment.","Buddha","buddhist","mindfulness,anxiety"),
 ("Holding on to anger is like grasping a hot coal with the intent of throwing it at someone.","Buddha","buddhist","forgiveness,peace"),
 ("The mind is everything. What you think you become.","Buddha","buddhist","mindset,purpose"),
 # --- islamic ---
 ("Indeed, with hardship comes ease.","Quran 94:6","islamic","resilience,faith"),
 ("And He found you lost and guided you.","Quran 93:7","islamic","faith,purpose"),
 ("Allah does not burden a soul beyond that it can bear.","Quran 2:286","islamic","resilience,faith"),
 ("The strong man is not the good wrestler; the strong man is only he who controls himself when angry.","Prophet Muhammad","islamic","discipline,peace"),
 # --- jewish ---
 ("Who is rich? He who is happy with his portion.","Pirkei Avot 4:1","jewish","gratitude,perspective"),
 ("It is not your duty to finish the work, but neither are you at liberty to neglect it.","Rabbi Tarfon","jewish","work,purpose"),
 ("If I am not for myself, who will be for me? And if not now, when?","Hillel","jewish","self-worth,action"),
 # --- hindu ---
 ("You have the right to work, but never to the fruit of work.","Bhagavad Gita 2:47","hindu","work,detachment"),
 ("The soul is neither born, and nor does it die.","Bhagavad Gita 2:20","hindu","peace,faith"),
 ("Perform your obligatory duty, because action is indeed better than inaction.","Bhagavad Gita 3:8","hindu","action,discipline"),
 # --- secular / psychology ---
 ("He who has a why to live can bear almost any how.","Viktor Frankl","secular","purpose,resilience"),
 ("Between stimulus and response there is a space. In that space is our power to choose our response.","Viktor Frankl","secular","control,mindfulness"),
 ("Whether you think you can or you think you can't, you're right.","Henry Ford","secular","mindset,confidence"),
 ("The only way out is through.","Robert Frost","secular","resilience,work"),
 ("Comparison is the thief of joy.","Theodore Roosevelt","secular","self-worth,gratitude"),
 ("What you do every day matters more than what you do once in a while.","Gretchen Rubin","secular","discipline,habits"),
 ("You do not rise to the level of your goals. You fall to the level of your systems.","James Clear","secular","habits,discipline"),
 ("Courage is resistance to fear, mastery of fear — not absence of fear.","Mark Twain","secular","courage,confidence"),
 # --- affirmations (first person, the "affirmation" mode) ---
 ("I am allowed to take up space exactly as I am.","affirmation","affirmation","self-worth,confidence"),
 ("I am becoming the person I needed when I was younger.","affirmation","affirmation","self-worth,purpose"),
 ("I do not have to be finished to be worthy.","affirmation","affirmation","self-worth,perfectionism"),
 ("My pace is not my worth.","affirmation","affirmation","self-worth,perfectionism"),
 ("I can begin again, as many times as it takes.","affirmation","affirmation","resilience,habits"),
 ("I choose what deserves my attention today.","affirmation","affirmation","control,mindfulness"),
 ("I am safe in this moment, and this moment is enough.","affirmation","affirmation","anxiety,mindfulness"),
 ("What I practice grows stronger.","affirmation","affirmation","habits,mindset"),
]
TRADITIONS = ["stoic","christian","buddhist","islamic","jewish","hindu","secular","affirmation"]
TAGS = ["resilience","anxiety","purpose","discipline","gratitude","self-worth","confidence",
        "peace","mindfulness","habits","courage","love","work","perspective","forgiveness"]
