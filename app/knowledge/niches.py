"""Niche knowledge base: hashtag tiers, seed keywords and content angles.

Hashtags are split in three tiers because that is what actually decides reach:
  broad  – huge, ultra-competitive (discovery lottery)
  mid    – topic communities (100k–2M posts)
  niche  – small, specific tags where a fresh reel can actually rank
"""
from __future__ import annotations

# Hashtags that are widely reported as spammy / restricted / banned.
# They get filtered out automatically before publishing.
BANNED_HASHTAGS = {
    "followforfollow", "followforfollowback", "f4f", "l4l", "likeforlike",
    "likeforlikes", "like4like", "follow4follow", "fbf", "sfs", "lml",
    "tagsforlikes", "instagood", "photooftheday", "picoftheday",
    "kissing", "curvy", "bikinibody", "hardworkpaysoff", "deskgram",
    "snapchat", "tgif", "beastmode", "youngmodel", "pushups", "saltwater",
    "skateboarding", "killer", "nude", "sex", "adult", "dating", "girls",
    "brain", "elevator", "dictionary", "singlelife", "gadget",
}


def _t(block: str) -> list[str]:
    return ["#" + t for t in block.split()]


_L = lambda *parts: [tag for part in parts for tag in _t(part)]  # noqa: E731


NICHE_LIBRARY: dict[str, dict] = {
    "general": {
        "label": "General / Lifestyle",
        "emoji": "✨",
        "angles": ["routine", "life update", "behind the scenes", "quick tip", "story time"],
        "broad": _L("reels reelsindia explore explorepage trending viral trendingreels"),
        "mid": _L("lifestyle lifestyleindia dailyroutine indiancreator contentcreator "
                  "smallcreator realtalk lifeupdate motivationdaily"),
        "niche": _L("lifestylebloggerindian genzindia storytimeindia dailyvlogindia "
                    "creatoreconomy reelskar dailyinspiration indianreels"),
        "keywords": ["lifestyle", "routine", "tips", "story", "creator", "india", "vlog", "day in life"],
    },
    "fitness": {
        "label": "Fitness & Gym",
        "emoji": "💪",
        "angles": ["form check", "beginner mistake", "30-day challenge", "no-equipment workout", "myth bust"],
        "broad": _L("fitness gym workout reelsindia fitindia explore"),
        "mid": _L("fitnessmotivation fitnessindia homeworkout gymindia bodybuildingindia "
                  "fitnesstips workoutmotivation indianfitness fatloss"),
        "niche": _L("homeworkoutindia beginnerworkout formcheck noequipmentworkout "
                    "desiworkout fitnessreels dailyworkout fatlossjourney musclegain "
                    "calisthenicsindia mobilityworkout gymtipsindia"),
        "keywords": ["workout", "fitness", "gym", "fat loss", "muscle", "home workout",
                     "diet", "protein", "form", "abs", "exercise", "squat", "pushup", "plank", "cardio", "yoga", "dumbbell", "stretch", "bulk", "cutting", "reps", "sets"],
    },
    "health": {
        "label": "Health & Wellness",
        "emoji": "🌿",
        "angles": ["morning routine", "food swap", "sleep fix", "gut health", "stress reset"],
        "broad": _L("health wellness reelsindia explore selfcare"),
        "mid": _L("healthylifestyle healthtipsindia wellnessindia guthealth "
                  "immunitybooster sleepbetter selfcareindia"),
        "niche": _L("healthylivingindia morningroutineindia healthylifestyleindia "
                    "holistichealth ayurvedatips nutritiontips hydrationtips "
                    "mentalwellbeingindia"),
        "keywords": ["health", "wellness", "sleep", "gut", "immunity", "routine",
                     "ayurveda", "stress", "hydration", "nutrition"],
    },
    "food": {
        "label": "Food & Recipes",
        "emoji": "🍲",
        "angles": ["5-min recipe", "street food hunt", "one-pan meal", "healthy swap", "recipe hack"],
        "broad": _L("food foodie reelsindia recipe explore"),
        "mid": _L("indianfood streetfoodindia foodieindia easyrecipes "
                  "homecooking recipeoftheday indianrecipes foodbloggerindia"),
        "niche": _L("easyrecipeindia quickrecipes 5minuterecipes desifood "
                    "indianstreetfood highproteinmeals mealprepindia "
                    "kitchenhacks recipevideo foodreelsindia"),
        "keywords": ["recipe", "food", "street food", "protein", "meal prep",
                     "snack", "kitchen", "healthy recipe", "dessert", "paneer", "biryani", "cook", "chai", "curry", "dal", "roti", "breakfast", "lunch", "dinner", "coffee", "bowl", "taste", "cafe"],
    },
    "travel": {
        "label": "Travel",
        "emoji": "🏔️",
        "angles": ["hidden gem", "budget itinerary", "solo trip", "packing hack", "weekend escape"],
        "broad": _L("travel wanderlust reelsindia explore"),
        "mid": _L("travelindia incredibleindia indiatravel budgettravel "
                  "solotravel travelvlog indiatourism hillstation"),
        "niche": _L("offbeatplacesindia budgettravelindia travelreelsindia "
                    "weekendgetawayindia hiddenplacesindia travelgramindia "
                    "backpackingindia roadtripindia"),
        "keywords": ["travel", "trip", "budget", "itinerary", "hill station",
                     "beach", "solo", "weekend", "hidden place", "hill", "backpack", "hostel", "trek", "temple", "tourist", "vacation", "hidden", "weekend getaway"],
    },
    "fashion": {
        "label": "Fashion & Style",
        "emoji": "👗",
        "angles": ["outfit formula", "thrift haul", "styling 1 piece 3 ways", "what to wear", "fit check"],
        "broad": _L("fashion style ootd reelsindia explore"),
        "mid": _L("fashionindia outfitideas indianfashion streetstyle "
                  "styleinspo outfitinspo thriftindia mensfashionindia"),
        "niche": _L("outfitideasindia budgetfashionindia fashionreelsindia "
                    "stylingtipsindia thriftstorefinds indianstreetstyle "
                    "capsulewardrobe affordablefashionindia"),
        "keywords": ["outfit", "style", "fashion", "thrift", "look", "wear", "haul"],
    },
    "beauty": {
        "label": "Beauty & Skincare",
        "emoji": "💄",
        "angles": ["5-min makeup", "skincare routine", "product truth", "beginner mistakes", "glow trick"],
        "broad": _L("beauty makeup skincare reelsindia explore"),
        "mid": _L("skincareindia makeupindia beautyhacks indianbeauty "
                  "skincareroutine makeupreels glowingskin"),
        "niche": _L("skincaretipsindia makeupforbeginners indianmakeupartist "
                    "glowingskinroutine affordablemakeupindia haircaretipsindia "
                    "beautyreelsindia dermatips"),
        "keywords": ["skincare", "makeup", "glow", "hair", "serum", "acne",
                     "sunscreen", "routine", "lipstick", "foundation", "dermat"],
    },
    "business": {
        "label": "Business & Entrepreneurship",
        "emoji": "📈",
        "angles": ["case study", "mistake I made", "client lesson", "pricing truth", "0 to 1 story"],
        "broad": _L("business entrepreneur startups reelsindia explore"),
        "mid": _L("businessindia entrepreneurship startupsindia businessideas "
                  "sidehustle smallbusinessindia founders indianstartups"),
        "niche": _L("businessgrowthindia onlinemoneyindia digitalbusiness "
                    "freelancerindia smallbusinesstips clientacquisition "
                    "startupreelsindia entrepreneurmindset"),
        "keywords": ["business", "startup", "client", "revenue", "hustle",
                     "marketing", "sales", "freelance", "agency", "pitch", "founder"],
    },
    "finance": {
        "label": "Finance & Investing",
        "emoji": "💰",
        "angles": ["₹1L plan", "mistake to avoid", "tax hack", "SIP explained", "salary breakdown"],
        "broad": _L("finance money investing reelsindia explore"),
        "mid": _L("personalfinanceindia investingindia stockmarketindia "
                  "mutualfunds savings moneygoals financialfreedomindia"),
        "niche": _L("sipkaro firstsalarytips taxplanningindia "
                    "financialliteracyindia investingforbeginners "
                    "creditscoreindia budgetplanning emergencyfundindia"),
        "keywords": ["money", "invest", "sip", "saving", "tax", "salary",
                     "budget", "credit", "finance", "mutual", "stock", "loan", "insurance", "crore", "lakh"],
    },
    "tech": {
        "label": "Tech & Gadgets",
        "emoji": "💻",
        "angles": ["tool I use daily", "AI trick", "hidden setting", "buying guide", "automation"],
        "broad": _L("tech gadgets ai reelsindia explore"),
        "mid": _L("techindia aitools gadgetreview technology "
                  "techtips codingindia smartphoneindia"),
        "niche": _L("aitoolsindia productivityhacks techreviewsindia "
                    "codingtips sidelinehustle techtokindia appsthathelpyou "
                    "automationtips"),
        "keywords": ["ai", "app", "tool", "phone", "laptop", "coding",
                     "automation", "productivity", "gadget", "python", "software", "chatgpt"],
    },
    "education": {
        "label": "Education & Learning",
        "emoji": "📚",
        "angles": ["60-sec concept", "exam hack", "notes trick", "common error", "revision loop"],
        "broad": _L("education study students reelsindia explore"),
        "mid": _L("studyhacks studytips examtips neetpreparation "
                  "jeePreparation englishspeaking indianstudents"),
        "niche": _L("studymotivationindia conceptclarity examstrategy "
                    "notesmaking englishspeakingpractice "
                    "competitiveexamsindia learnwithreels"),
        "keywords": ["exam", "study", "concept", "notes", "english",
                     "preparation", "revision", "tips", "neet", "jee", "upsc", "grammar", "syllabus", "student"],
    },
    "motivation": {
        "label": "Motivation & Mindset",
        "emoji": "🔥",
        "angles": ["hard truth", "5am lesson", "failure story", "one rule", "discipline"],
        "broad": _L("motivation mindset discipline reelsindia explore"),
        "mid": _L("motivationindia selfimprovement successmindset "
                  "growthmindset dailyquotes hindimotivation"),
        "niche": _L("disciplineovermotivation consistencywins "
                    "selfgrowthindia mindsetmatters morningroutineindia "
                    "motivationalreels successhabits"),
        "keywords": ["discipline", "habit", "mindset", "growth", "focus",
                     "success", "consistency", ],
    },
    "entertainment": {
        "label": "Entertainment & Comedy",
        "emoji": "🎬",
        "angles": ["relatable skit", "POV", "desi problem", "texting moment", "family reaction"],
        "broad": _L("funny comedy meme reelsindia explore"),
        "mid": _L("indiancomedy funnyreels relatable desicomedy "
                  "comedyskit entertainmentindia trendingreels"),
        "niche": _L("relatablecomedyindian comedyreelsindia "
                    "desifunny dailycomedy skitindia laughingoutloud "
                    "indianmemes familycomedy"),
        "keywords": ["funny", "skit", "relatable", "comedy", "pov", "meme", "joke", "office"],
    },
    "music": {
        "label": "Music & Dance",
        "emoji": "🎵",
        "angles": ["cover", "choreo loop", "beat drop", "singing practice", "new track"],
        "broad": _L("music dance reelsindia explore trending"),
        "mid": _L("indianmusic indiandance coversong musicreels "
                  "dancecover indiesong singerindia"),
        "niche": _L("acousticcoverindia dancecoverindia reelsmusic "
                    "indieartistindia bollywooddance dancepracticeindia "
                    "vocaltips"),
        "keywords": ["music", "dance", "song", "cover", "beat", "choreo", "guitar", "singing"],
    },
    "photography": {
        "label": "Photography & Editing",
        "emoji": "📸",
        "angles": ["one setting", "edit in 30s", "phone photography", "light trick", "preset"],
        "broad": _L("photography photo editing reelsindia explore"),
        "mid": _L("photographytips mobilephotography photooftheday "
                  "editingtips indianphotographer"),
        "niche": _L("mobilephotographyindia lightroompresets camera "
                    "settings tutorial photoedit tutorial reels cinematic"),
        "keywords": ["photo", "camera", "edit", "lightroom", "preset",
                     "setting", "cinematic", "shoot", "lens"],
    },
    "gaming": {
        "label": "Gaming & Esports",
        "emoji": "🎮",
        "angles": ["clutch", "settings", "beginner guide", "mythbust", "setup tour"],
        "broad": _L("gaming gamer gamingcommunity reelsindia explore"),
        "mid": _L("gamingindia bgmi esports valorantindia gamingreels "
                  "mobilegaming freefireindia"),
        "niche": _L("bgmitips valorantclips pcgamingindia gamingtips "
                    "clutchmoment setupindia gaminglifeindia"),
        "keywords": ["game", "gaming", "bgmi", "valorant", "setup", "clutch", "gameplay", "fps", "gamer"],
    },
    "realestate": {
        "label": "Real Estate & Interiors",
        "emoji": "🏠",
        "angles": ["₹ budget tour", "before after", "staging trick", "loan truth", "small room hack"],
        "broad": _L("realestate interiors home reelsindia explore"),
        "mid": _L("realestateindia interiorindia homedecor "
                  "propertyindia hometour rentalindia"),
        "niche": _L("smallsroomhacks budgetinteriorindia homestylingindia "
                    "propertytipsindia rentaltips first homebuyerindia "
                    "interiorreelsindia"),
        "keywords": ["home", "interior", "rent", "property", "loan",
                     "budget", "decor", "1bhk", "2bhk", "home tour", "flat"],
    },
    "parenting": {
        "label": "Parenting & Family",
        "emoji": "👨‍👩‍👧",
        "angles": ["5-min activity", "meal hack", "tantrum tip", "newborn truth", "mom hack"],
        "broad": _L("parenting momlife family reelsindia explore"),
        "mid": _L("parentingindia momhacks indianmom kidsactivities "
                  "dadlife parentingtips"),
        "niche": _L("momhackindia toddlerfood kidsactivitiesindia "
                    "parentingreels newmomtips indianparents familytimeindia"),
        "keywords": ["kid", "baby", "parenting", "mom", "toddler", "activity", "kids", "dad", "school"],
    },
    "devotion": {
        "label": "Devotion & Spirituality",
        "emoji": "🕉️",
        "angles": ["mantra loop", "morning ritual", "story", "temple visit", "meaning"],
        "broad": _L("bhakti spiritual reelsindia explore"),
        "mid": _L("bhaktiindia devotiona spiritualindia "
                  "bhajans hindugods sanatandharma"),
        "niche": _L("bhaktireels bhajansindia mantrachants "
                    "mandirindia morningpuja devotionalvideo "
                    "spiritualreelsindia"),
        "keywords": ["bhakti", "mantra", "puja", "temple", "spiritual",
                     "bhajan", "story", "shiv", "krishna", "ram"],
    },
}


def niche_info(niche: str | None) -> dict:
    return NICHE_LIBRARY.get((niche or "").lower(), NICHE_LIBRARY["general"])


def niche_choices() -> list[dict[str, str]]:
    return [
        {"value": key, "label": val["label"], "emoji": val["emoji"]}
        for key, val in NICHE_LIBRARY.items()
    ]
