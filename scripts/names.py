"""Conservative checks for person names, URLs and file-system paths in short free text (labels, tags, paragraphs).

Shared by the measure-* skills. Counts-only outputs must never carry a person's name; these checks err on the side of
refusing a label or a paragraph, which the user can simply reword."""
from __future__ import annotations

import re

# Common given names across many languages (lowercase). Ambiguous ones that are also ordinary English words are in
# AMBIGUOUS and only count when written as a capitalised name next to another capitalised word.
GIVEN_NAMES = set("""
aaron abby abdul abhay abhi abhijit abhinav abhishek abigail adam aditi aditya adrian ahmed ahmad aisha ajay akash akhil
akshay alan albert alex alexa alexander alexandra alexis ali alice alicia alisha amanda amar amber amelia amir amit amol
amy ana anand ananya andre andrea andrew andy angela anil anika anil anita anjali ankit ankita ankur anna anne anthony
anuj anup anupam anushka aravind archana arjun arnav arun aryan ashok ashwin asha astrid aurora avinash
ayesha barbara ben benjamin bhavna bob brad brandon brenda brian brittany bruno caleb carl carla carlos carmen
caroline carol catherine charles charlie charlotte chen chetan chloe chris christian christina christopher claire clara
daniel danielle darius david deepa deepak deepika derek dev devansh devika dhruv diana diego dinesh divya dmitri dominic
donald dylan edward elena elijah elizabeth ella ellie emily emma eric erik ethan eva evan fatima felix fernando fiona
francesca francis gabriel gautam george girish gita gopal greg gregory hamza hannah hari harish 
 hassan heena helen hemant henry hiroshi hitesh hugo ian igor imran irene isaac isabel isabella ishaan ishita ivan
jack jacob james jamie jana jane janet jasmine jason javier jay jayesh jean jeff jennifer jessica jitendra joan joe joel
john jonathan jordan jorge jose joseph josh joshua juan julia julian julie justin kabir kai kajal kamal karan karen
karthik kate katherine kavita kavya kenji kevin kim kiran kishore krishna kunal kyle lakshmi laura lauren leah lena leo
leon liam lily linda lisa liu lokesh lucas lucy luis luke madhav mahesh mahima maria mariam mark martin mary mateo matt
matthew maya meera megan mehul melissa mia michael michelle mihir miguel mike milan mohammed mohit mohan monica muhammad
mukesh nadia naman naveen neha nikita nilesh nina nisha nitin noah noor olga oliver olivia omar pablo pallavi
pankaj paras parth patrick paul pavan pedro peter pooja prachi pradeep prakash pranav prasad prashant pratik praveen
preeti prem priya priyanka rachel radhika rafael rahul raj rajat rajesh rajiv rakesh ram ramesh rani ravi rebecca rekha
riya robert rohan rohit roman ronak rosa roy ruby ruchi rupesh ryan sachin sagar sahil sai sakshi salman sam samantha
samir samuel sana sandeep sandra sanjay sanket santosh sara sarah satish saurabh sean sergei shalini shankar sharad
shilpa shivam shreya shruti siddharth simran sneha sofia sonal sophia sophie srinivas stefan stephanie steven
sudhir suman sumit sunil sunita suraj suresh sushant swati tanvi tanya tarun taylor tejas thomas tim timothy tina tom
tushar tyler uday umesh usha utkarsh vaibhav varun vasant vedant vicky vijay vikas vikram vinay vineet vinod
vipul vishal vivek wei william xavier yash yogesh yuki yusuf zara zoe
""".split())
AMBIGUOUS = set("""
art bill dawn faith frank grace hope jack joy june mark max may rose summer will chase drew sky river sage hunter
page paige ray rich gene penny holly ivy jade ruby amber crystal destiny harmony iris lily rosa ana kim tim tom sam
dev sai ram jay raj kai roman milan jordan julia aurora hugo leo prem hari amar
""".split())
DISTINCT = GIVEN_NAMES - AMBIGUOUS

# Capitalised words that start common product, engine or tool names, so "Unity Hub" or "Visual Studio" is not a person.
NOT_NAME_WORDS = set("""
unity unreal godot cocos blender maya houdini substance adobe photoshop illustrator figma canva miro notion slack discord
jira trello clickup linear asana confluence github gitlab bitbucket perforce plastic google play app store steam xbox
playstation nintendo switch firebase mixpanel sentry amplitude posthog visual studio rider android ios apple microsoft
amazon aws azure meta facebook instagram whatsapp telegram teams zoom gmail outlook drive dropbox box onedrive sketchup
autocad zbrush wwise fmod spine aseprite krita gimp davinci premiere after effects final cut audacity reaper fl ableton
""".split())

URL_RX = re.compile(r"(?i)\b(?:https?|ftp|ssh|git|file)://\S+|\bwww\.\S+|\b[a-z0-9-]+\.(?:com|io|net|org|dev|app|gg|co|ai|in|me)\b(?:/\S*)?")
ROOTED_PATH_RX = re.compile(r"(?:^|[^\w.])(?:~|\.{1,2})?/[\w.$@ -]+/|(?:^|[^\w.])/(?:Users|home|Volumes|private|tmp|var|mnt|"
                            r"media|root|opt|srv|data|etc|usr)\b|(?:^|[^A-Za-z])[A-Za-z]:[\\/]|\\\\[\w.$-]+\\")
WORD_RX = re.compile(r"[A-Za-z][A-Za-z']*")


def person_names(text: str) -> list:
    """Likely person names in `text`: a distinct given name in any case ("rahul", "Rahul"), or a capitalised given name
    (ambiguous ones included) followed by another capitalised word ("Mark Lee"). Product and tool names are skipped."""
    found = []
    words = [(m.group(0), m.start()) for m in WORD_RX.finditer(text or "")]
    for i, (w, _) in enumerate(words):
        lw = w.lower().strip("'-")
        nxt = words[i + 1][0] if i + 1 < len(words) else ""
        prev = words[i - 1][0].lower() if i else ""
        if lw in NOT_NAME_WORDS or prev in NOT_NAME_WORDS:
            continue
        if lw in DISTINCT:
            found.append(w)
        elif lw in AMBIGUOUS and w[:1].isupper() and nxt[:1].isupper() and nxt.lower() not in NOT_NAME_WORDS \
                and nxt.lower() not in GIVEN_NAMES | AMBIGUOUS:
            found.append(f"{w} {nxt}")
    return found


# Ordinary words that often follow a given name in product, project and game names ("krishna-run", "arjun-warrior"):
# a given name followed by one of these is a title, not a person.
TITLE_WORDS = set("""
run runner rush dash jump quest saga legend legends tales tale story stories war wars warrior warriors hero heroes
adventure adventures game games world worlds city cities kingdom kingdoms land lands island islands racing racer race
battle battles clash fight fighter fighters arena league cup cricket football soccer chess ludo puzzle puzzles match
blast escape survival survivor dungeon dungeons quest raid raiders rider riders runner tap idle tycoon simulator sim
studio studios project projects app apps client server backend frontend web site website api bot bots tool tools kit
engine core lib sdk demo test tests prototype proto mvp beta alpha alpha2 build builds release port mobile console pc
ios android vr ar online offline multiplayer party mania craft crafter farm farmer kitchen cafe restaurant shop store
pro plus max lite mini go x one two three remastered origins rising returns reborn chronicles odyssey journey trail
fashion style beauty dress makeover salon spa music dance karaoke cooking chef bakery pets pet zoo garden home house
fit fitness yoga words word quiz trivia cards card slots casino merge match3 hidden object stories
the of and in on at vs
""".split())
# Tag keys whose value is a thing, never a person; and keys whose value is a person.
THING_KEYS = {"project", "game", "engine", "genre", "platform", "category", "connector", "type", "kind", "studio",
              "team", "repo", "product", "tool", "lang", "language", "stage", "status", "year", "client", "source"}
PERSON_KEYS = {"owner", "author", "lead", "by", "credit", "credits", "dev", "developer", "artist", "designer",
               "programmer", "contact", "person", "name", "maintainer", "producer", "manager", "assignee"}


def _label_person(text: str) -> bool:
    """A full person name in a label value: a given name followed by a word that is not a title or product word
    ("jane roe", "Rahul Mehta"). A given name alone, or followed by a title word ("krishna-run"), is a title."""
    words = re.findall(r"[A-Za-z][A-Za-z']*", text or "")
    if re.fullmatch(r"[a-z0-9]+(?:[_-][a-z0-9]+)+", (text or "").strip()) and any(w.lower() in TITLE_WORDS for w in words):
        return False  # a slug like "zara-fashion-game" or "maya-quest-mobile" is a product or project name
    for i, w in enumerate(words[:-1]):
        lw, nxt = w.lower(), words[i + 1]
        ln = nxt.lower()
        if lw in NOT_NAME_WORDS or ln in NOT_NAME_WORDS or ln in TITLE_WORDS or len(ln) < 2:
            continue
        if lw in DISTINCT or (lw in AMBIGUOUS and w[:1].isupper() and nxt[:1].isupper()):
            return True
    return False


def label_problems(s: str) -> list:
    """Why a label or tag can't be written: a URL, a file-system path, or a person's name. Tags are read as
    key:value; a person key ("owner:", "lead:") with any given name is refused, a thing key ("project:", "engine:",
    "genre:") only with a full name."""
    out = []
    s = s or ""
    if URL_RX.search(s):
        out.append("a URL")
    if ROOTED_PATH_RX.search(s):
        out.append("a file-system path")
    key, sep, val = s.partition(":")
    if not sep or " " in key.strip():
        key, val = "", s
    key = key.strip().lower()
    if key in PERSON_KEYS:
        if any(w.lower() in GIVEN_NAMES | AMBIGUOUS for w in re.findall(r"[A-Za-z]+", val)) or _label_person(val):
            out.append("a person's name")
    elif _label_person(val) or _signal_name(val):
        out.append("a person's name")
    return out


def _signal_name(text: str) -> bool:
    """A given name right after a person word ("led by rahul", "art by Jane")."""
    words = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z']*", text or "")]
    sig = PERSON_KEYS | {"led", "made", "built", "written", "drawn", "and"}
    return any(w in sig and words[i + 1] in GIVEN_NAMES | AMBIGUOUS for i, w in enumerate(words[:-1]))
