"""Copywriting engine data: hooks, CTAs, filler lines, emojis, stopwords.

Everything is templated so the app produces a usable Indian-audience caption
without needing an LLM. When the user types a brief, the brief is what drives
the hook and body — that is where most of the quality comes from.
"""
from __future__ import annotations

LANGS = ("en", "hinglish", "hi")

LANG_LABEL = {"en": "English", "hinglish": "Hinglish", "hi": "हिंदी"}

# ── hook formulas ───────────────────────────────────────────────────────
# Do flavours: "skill" (how-to / advice niches) aur "showcase"
# (traval, comedy, music, fashion — jahan cheat-sheet hook odd lagta hai).
# {topic} → subject, {n} → small injected number.
HOOKS = {
    "hinglish": {
        "skill": [
            "{topic} — 90% log yahi galti karte hain 👇",
            "Agar {topic} me struggle kar rahe ho, ye reel tumhare liye hai 👇",
            "{topic}: 30 second me poora breakdown 👇",
            "Stop scrolling — {topic} ka sabse simple tarika 👇",
            "Beginner ho? {topic} yahin se start karo 👇",
            "Ye {n} cheezein {topic} me game change kar dengi 👇",
            "{topic} me log ye {n} mistake roz karte hain 👇",
            "Roz {n} minute — {topic} ka shortcut yahi hai 👇",
            "Maine {n} hafte {topic} pe diye — ye seekha 👇",
            "{topic} ka sabse underrated part 👇",
        ],
        "showcase": [
            "Isko scroll mat karo — {topic} ka ye part log miss kar dete hain 👇",
            "{topic} dekhne se pehle ye jaan lo 👇",
            "{topic} — 30 second me poora scene 👇",
            "Save kar lo — {topic} ka ye moment baad me kaam aayega 👇",
            "{topic} pe {n} log yahi poochte hain 👇",
            "Ye {n} second {topic} ka poora summary hai 👇",
            "End tak dekhna — {topic} ka best part last me hai 👇",
            "Aaj ka {topic} — bilkul real, bina filter 👇",
        ],
    },
    "en": {
        "skill": [
            "{topic} — 90% of people get this wrong 👇",
            "If you are struggling with {topic}, this one is for you 👇",
            "{topic}: the full breakdown in 30 seconds 👇",
            "Stop scrolling — the simplest way to {topic} 👇",
            "Beginner at {topic}? Start right here 👇",
            "These {n} things changed {topic} for me 👇",
            "The {n} mistakes people make with {topic} every day 👇",
            "{n} minutes a day — that is the whole {topic} shortcut 👇",
            "I spent {n} weeks on {topic} — here is what worked 👇",
            "The most underrated part of {topic} 👇",
        ],
        "showcase": [
            "Do not scroll past this — the one part of {topic} people miss 👇",
            "Before you see {topic}, know this 👇",
            "{topic} — the whole scene in 30 seconds 👇",
            "Save this — you will want this {topic} moment later 👇",
            "{n} people asked me this about {topic} 👇",
            "These {n} seconds are all of {topic}, summarised 👇",
            "Watch till the end — the best part of {topic} is last 👇",
            "Today's {topic} — real, no filter 👇",
        ],
    },
    "hi": {
        "skill": [
            "{topic} — 90% लोग यही गलती करते हैं 👇",
            "अगर {topic} में दिक्कत आ रही है, तो ये रील आपके लिए है 👇",
            "{topic}: 30 सेकंड में पूरा breakdown 👇",
            "रुको — {topic} का सबसे आसान तरीका 👇",
            "Beginner हो? {topic} यहीं से शुरू करो 👇",
            "ये {n} चीज़ें {topic} में फर्क ला देंगी 👇",
            "{topic} में लोग रोज़ ये {n} गलती करते हैं 👇",
            "रोज़ {n} मिनट — {topic} का शॉर्टकट यही है 👇",
        ],
        "showcase": [
            "स्क्रॉल मत करो — {topic} का ये हिस्सा लोग मिस कर देते हैं 👇",
            "{topic} देखने से पहले ये जान लो 👇",
            "{topic} — 30 सेकंड में पूरा नज़ारा 👇",
            "सेव कर लो — {topic} का ये पल बाद में काम आएगा 👇",
            "अंत तक देखना — {topic} का सबसे अच्छा हिस्सा आखिर में है 👇",
        ],
    },
}

# niche → hook flavour
SKILL_NICHES = {
    "fitness", "food", "education", "tech", "business", "finance", "health",
    "beauty", "photography", "realestate", "parenting", "motivation",
}

# ── body / value line pools (used when the brief is empty) ──────────────
BODY_LINES = {
    "hinglish": [
        "Sabse pehle basics — {topic} me consistency se pehle koi shortcut kaam nahi karta.",
        "Chhota start karo, lekin roz karo. {n} din me hi farak dikhna shuru hota hai.",
        "Log yahi galti karte hain: din 1 pe perfect chahiye, din 3 pe quit kar dete hain.",
        "Aaj hi ek chhota step lo — kal wahi step habit ban jayega.",
        "Result track karo, guess mat karo. Wahi cheez game badalti hai.",
        "Ye cheez free hai aur sabse zyada ignore ki jaati hai — patience.",
    ],
    "en": [
        "Start with the basics — nothing about {topic} works before consistency does.",
        "Start small, but start daily. You will notice a difference in {n} days.",
        "The real mistake: expecting perfection on day 1, then quitting by day 3.",
        "Take one small step today — tomorrow that same step becomes a habit.",
        "Track the result instead of guessing. That is the actual game changer.",
        "The most ignored and most free thing here is patience.",
    ],
    "hi": [
        "सबसे पहले basics — {topic} में consistency से पहले कोई शॉर्टकट काम नहीं करता।",
        "छोटा शुरू करो, लेकिन रोज़ करो। {n} दिन में फर्क दिखने लगता है।",
        "असली गलती: पहले दिन perfect चाहिए, तीसरे दिन छोड़ देते हैं।",
        "आज एक छोटा कदम लो — कल वही आदत बन जाएगी।",
        "नतीजा track करो, अंदाज़ा मत लगाओ।",
    ],
}

# Niches where generic "advice" lines sound wrong (visual / entertainment)
BODY_LINES_NEUTRAL = {
    "hinglish": [
        "Poori detail video me hai — loop pe dekh lena 👀",
        "Ye chhota detail hi sabse zyada miss hota hai.",
        "End tak dekhna, last 2 second ka part kaam ka hai.",
        "Aasan laga to kal khud try karke dekho 👇",
    ],
    "en": [
        "The full detail is in the video — watch it on loop 👀",
        "This tiny detail is what most people miss.",
        "Stay till the end, the last two seconds matter.",
        "Save it and try it yourself tomorrow 👇",
    ],
    "hi": [
        "पूरी जानकारी वीडियो में है — लूप पे देख लो 👀",
        "यही छोटी डिटेल सबसे ज़्यादा छूटती है।",
        "अंत तक देखना, आखिरी 2 सेकंड काम के हैं।",
    ],
}

VISUAL_NICHES = {
    "food", "travel", "fashion", "beauty", "entertainment", "music", "gaming",
    "photography", "realestate", "parenting", "devotion", "general",
}

# ── CTA library ─────────────────────────────────────────────────────────
CTAS = {
    "hinglish": [
        "Save karo 🔖 aur ek dost ko bhejo jo ye zaroor try karega.",
        "Comment me 'YES' likho agar aaj se start kar rahe ho 👇",
        "Follow karo — is topic pe har hafte ek nayi reel aati hai.",
        "Share karo un logon ke saath jo {topic} me struggle kar rahe hain.",
        "Part 2 chahiye? Comment karo '2' 👇",
        "Bookmark kar lo, kal kaam aayega 🔖",
    ],
    "en": [
        "Save this 🔖 and send it to one friend who needs it.",
        "Comment 'YES' if you are starting today 👇",
        "Follow for one new reel on this every week.",
        "Share it with someone who is struggling with {topic}.",
        "Want part 2? Comment '2' 👇",
        "Bookmark it — you will need this tomorrow 🔖",
    ],
    "hi": [
        "सेव करो 🔖 और एक दोस्त को भेजो।",
        "कमेंट में 'YES' लिखो अगर आज से शुरू कर रहे हो 👇",
        "फॉलो करो — इस topic पर हर हफ्ते नई रील आती है।",
        "उन लोगों के साथ शेयर करो जिन्हें इसकी ज़रूरत है।",
        "Part 2 चाहिए? कमेंट करो '2' 👇",
    ],
}

# ── tone flavours ───────────────────────────────────────────────────────
TONE_OPENERS = {
    "friendly": {"hinglish": "Chalo seedha point pe aate hain 👇", "en": "Let's get straight to the point 👇", "hi": "सीधे बात पर आते हैं 👇"},
    "bold": {"hinglish": "Sach suno, sugarcoat nahi 👇", "en": "Hard truth, no sugar-coating 👇", "hi": "सच सुनो, बिना लाग-लपेट 👇"},
    "professional": {"hinglish": "3 practical steps 👇", "en": "3 practical steps 👇", "hi": "3 practical steps 👇"},
    "funny": {"hinglish": "Mehnat kam, drama zyada 😅👇", "en": "Low effort, high drama 😅👇", "hi": "कम मेहनत, ज़्यादा drama 😅👇"},
    "inspirational": {"hinglish": "Aaj se ek naya start 👇", "en": "A fresh start, today 👇", "hi": "आज से एक नई शुरुआत 👇"},
}

EMOJIS = {
    "none": [],
    "low": ["✨", "👇"],
    "medium": ["✨", "🔥", "👇", "💯", "✅", "🎯"],
    "high": ["✨", "🔥", "👇", "💯", "✅", "🎯", "😮", "🚀", "❤️", "🙌", "⚡", "📌"],
}

# ── keyword extraction ──────────────────────────────────────────────────
STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "than", "so", "to", "of",
    "in", "on", "at", "for", "with", "from", "by", "is", "are", "was", "were",
    "be", "been", "this", "that", "these", "those", "it", "its", "i", "me",
    "my", "we", "our", "you", "your", "he", "she", "they", "them", "his",
    "her", "do", "does", "did", "how", "what", "why", "when", "where", "which",
    "new", "best", "top", "very", "just", "also", "can", "will", "should",
    "ka", "ki", "ke", "ko", "se", "me", "mein", "hai", "hain", "ho", "hoga",
    "kya", "ye", "yeh", "wo", "woh", "aur", "par", "bhi", "nahi", "na",
    "kar", "karo", "karna", "karne", "karte", "liye", "ek", "aap", "aapka",
    "mera", "meri", "hum", "sab", "jo", "jab", "tab", "pe", "per", "kaise",
    "kyun", "kuch", "bahut", "bohat", "is", "us", "apne", "apni", "video",
    "reel", "reels", "instagram", "follow", "like", "share", "save", "comment",
    "part", "full", "watch", "link", "bio",
}

# Words that make a hook feel like clickbait-spam; the scorer penalises them.
RISKY_WORDS = {
    "guaranteed", "100%", "1000%", "free money", "instantly rich", "lakhs in",
    "crores in", "hack the", "loophole", "secret formula of", "double your",
}

# ── growth playbook shown in the UI ─────────────────────────────────────
PLAYBOOK = [
    {
        "title": "Pehle 1.5 second = poori reach",
        "detail": "Hook video ke pehle frame pe hi dikhna chahiye. Scroll rukna chahiye 1.5s ke andar, "
                  "warna Instagram aage distribution band kar deta hai.",
        "tags": ["hook", "retention"],
    },
    {
        "title": "Caption ka pehla 125 character hi search me dikhta hai",
        "detail": "Keyword wahi pe rakho (jaise 'beginner home workout'), hashtag se pehle. "
                  "Instagram caption + on-screen text dono ko search signal maanta hai.",
        "tags": ["seo", "caption"],
    },
    {
        "title": "Hashtags: 3 tier mix, 30 tak spam nahi",
        "detail": "2 broad (discovery), 5 mid (community), 4–5 niche (jahan aap rank kar sakte ho). "
                  "Sirf #viral #trending lagane se reach nahi aati — competition hi badhti hai.",
        "tags": ["hashtags"],
    },
    {
        "title": "Saves + shares > likes",
        "detail": "Algorithm ke liye save/share sabse strong signal hai. CTA me 'save karo' aur "
                  "'bhejo' dono maango — ye free reach hai.",
        "tags": ["engagement"],
    },
    {
        "title": "Pehle 60 minute me comment reply",
        "detail": "First hour ki engagement velocity distribution decide karti hai. "
                  "Post karke 20 minute ke liye phone chhod do mat — reply karo.",
        "tags": ["engagement", "timing"],
    },
    {
        "title": "9:16 + 1080×1920 + 7–30 second",
        "detail": "Reels tab eligibility: 9:16, 5–90s, H.264/AAC, 100MB se kam. "
                  "7–15s loop hone wali Reels sabse zyada baar replay hoti hain.",
        "tags": ["technical"],
    },
    {
        "title": "Trending audio, par apni awaaz bhi",
        "detail": "Trending sound discovery me help karta hai, voiceover retention badhata hai. "
                  "API se music library nahi lagti — audio video ke andar hi hona chahiye.",
        "tags": ["audio"],
    },
    {
        "title": "Consistency > perfect timing",
        "detail": "Hafte me 3–5 Reels, fixed slots pe. Median engagement rate hi asli metric hai, "
                  "ek viral Reel se pattern mat nikaalo.",
        "tags": ["timing", "consistency"],
    },
]
