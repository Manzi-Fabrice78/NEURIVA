"""NEURIVA question matcher: a small AI that works without any API.

It turns text into groups of 3 letters, weights rare groups more (TF-IDF) and picks the
closest example question (cosine similarity). Answers are written by people, not generated.
"""
import json, math, re, urllib.parse, urllib.request
from collections import Counter

BRAIN = "https://www.ninds.nih.gov/publications/know-your-brain-brain-basics"
SLEEP = "https://www.ninds.nih.gov/publications/understanding-sleep-brain-basics"
HEALTH = "https://www.who.int/health-topics/brain-health"
# (example questions, answer, more detail, quiz question, quiz answer, source link or "")
TOPICS = [
    ("hello|hi there|good morning|muraho|bite", "Hello! Ask me about memory, sleep, study methods, the brain, stress or epilepsy. Please write in English.", "", "", "", ""),
    ("how does memory work|what is memory|how do we remember things", "Memory involves taking information in, storing it and bringing it back.", "Practising recall helps you find the information again later.", "What are three steps of memory?", "Taking in, storing and bringing back.", BRAIN),
    ("why do i forget|forgetting curve|i keep forgetting what i study", "Forgetting is normal. Recall often falls with time.", "Reviewing from memory on several different days helps.", "What helps against forgetting?", "Spaced recall practice.", ""),
    ("how can i study better|tips for exams|how to revise|best way to learn", "Close your notes, answer from memory, then check.", "Short sessions spread over days usually beat one long night.", "What should you do before checking your notes?", "Try to answer from memory.", ""),
    ("is sleeping good for my memory|why is sleep important|does sleep help memory|staying up all night to study", "Sleep helps the brain keep what you learned.", "Staying up all night can make it harder to focus and remember.", "Why sleep after studying?", "It helps keep what you learned.", SLEEP),
    ("what are the parts of the brain|what does the cerebellum do|cerebrum and brainstem", "The cerebrum supports thinking and movement, the cerebellum coordination, and the brainstem breathing and heart rate.", "The two halves of the cerebrum communicate with each other.", "Which part helps coordination?", "The cerebellum.", BRAIN),
    ("what is a neuron|how do nerve cells communicate|what is a synapse", "A neuron is a nerve cell that passes signals to other cells.", "Signals often cross small gaps called synapses using chemicals.", "What is the gap between neurons called?", "A synapse.", BRAIN),
    ("what is the hippocampus|what does the amygdala do|where do emotions come from", "The hippocampus helps form memories. The amygdala is involved in emotions such as fear.", "Many brain areas work together for emotion and memory.", "Which part helps form memories?", "The hippocampus.", BRAIN),
    ("what is neuroplasticity|can my brain change|can i grow my brain", "Neuroplasticity means the brain can change its connections with learning and experience.", "Practice over time matters more than one long effort.", "What is neuroplasticity?", "The brain changing with experience.", ""),
    ("how can i concentrate|my phone distracts me|what is attention", "Attention is limited, so do one task at a time.", "Put your phone away and take short breaks.", "Why avoid multitasking?", "Switching tasks costs focus.", ""),
    ("i feel stressed about exams|how does stress affect the brain|anxious before a test", "Exam stress is common. Strong or lasting stress can disturb sleep and focus.", "Rest, move and talk to someone you trust. Ask for professional help if it continues.", "Name one thing that can help with stress.", "Talking to someone you trust.", HEALTH),
    ("is exercise good for the brain|does sport help learning", "Regular physical activity supports brain health.", "It can also help you sleep.", "How can exercise help?", "It supports brain health and sleep.", HEALTH),
    ("what is epilepsy|what are seizures|is epilepsy contagious", "Epilepsy is a long-term brain condition with repeated seizures. It is not contagious.", "A health professional can help many people control seizures.", "Is epilepsy contagious?", "No.", "https://www.who.int/news-room/fact-sheets/detail/epilepsy"),
    ("what is a stroke|signs of stroke", "A stroke happens when blood flow to part of the brain is disrupted. It is an emergency.", "Watch for a drooping face, a weak arm or difficult speech, and get emergency help at once.", "Name one warning sign of stroke.", "Drooping face, weak arm or difficult speech.", "https://www.stroke.nih.gov:443/sites/default/files/documents/infographics-signs_508C.pdf"),
    ("what is dementia|what is alzheimer", "Dementia is a group of symptoms affecting memory and thinking enough to disturb daily life.", "It is not a normal part of ageing. Alzheimer's disease is one cause.", "Is dementia a normal part of ageing?", "No.", HEALTH),
    ("what is working memory|short term memory", "Working memory holds a little information while you use it.", "Writing steps down reduces the load on it.", "What is working memory for?", "Holding information while using it.", ""),
    ("what is long term memory", "Long-term memory stores information for long periods, from days to years.", "It includes facts, events and skills.", "Name something kept in long-term memory.", "A fact, an event or a skill.", ""),
    ("what is retrieval practice|testing myself", "Retrieval practice means pulling an answer from memory instead of rereading it.", "Flashcards and practice questions are two ways to do it.", "Is rereading retrieval practice?", "No.", ""),
    ("what is spaced repetition|spacing effect", "Spaced repetition means reviewing with gaps between sessions.", "NEURIVA's memory page uses a model to suggest the gap.", "What is left between reviews?", "A gap of time.", ""),
    ("how do habits form|how to build a study habit", "Habits form when an action is repeated in the same situation.", "Start small, such as five minutes at the same time each day.", "How should a new habit start?", "Small and regular.", ""),
    ("what do the frontal lobes do|planning and decisions", "The frontal lobes help with planning, decisions and controlling movement.", "They continue developing into early adulthood.", "Which lobes help with planning?", "The frontal lobes.", BRAIN),
    ("which part of the brain helps us see|occipital lobe|how does vision work", "The occipital lobes, at the back of the head, process what the eyes send.", "Other areas help work out what you are seeing.", "Which lobes process vision?", "The occipital lobes.", BRAIN),
    ("how do we hear and understand language|temporal lobe", "The temporal lobes help with hearing, language and memory.", "Language uses several connected areas.", "Which lobes help with hearing?", "The temporal lobes.", BRAIN),
    ("what does the parietal lobe do|sense of touch", "The parietal lobes help process touch and the position of your body.", "They also help with understanding space.", "Which lobes process touch?", "The parietal lobes.", BRAIN),
    ("what is the spinal cord|nervous system", "The nervous system includes the brain, spinal cord and nerves.", "The spinal cord carries signals between the brain and the body.", "What carries signals between brain and body?", "The spinal cord and nerves.", BRAIN),
    ("do we only use ten percent of our brain|brain myths", "No, the idea that we use only ten percent of the brain is a myth.", "Different areas are active at different times.", "Do we use only ten percent?", "No.", ""),
    ("what are neural networks|brain inspired ai|machine learning", "Artificial neural networks are computer models loosely inspired by neurons.", "They learn by adjusting numbers from examples, and are far simpler than a brain.", "Are they the same as a brain?", "No.", ""),
    ("how is ai used in the world|uses of ai|where do people use ai", "AI is used in phones, search, translation, maps, schools, farming, health care and transport.", "Most AI systems are built for particular kinds of tasks and can make mistakes.", "Name two places AI is used.", "For example translation and farming.", ""),
    ("how is ai used in health care|ai in hospitals", "AI can help health workers look for patterns in medical images and organise information.", "Trained professionals still need to check results and make decisions.", "Who should check AI results in health care?", "Trained professionals.", ""),
    ("how is ai used in education|ai in schools|ai for students", "AI can explain ideas, create practice questions and suggest what to review.", "Check its answers and follow your school's rules on using it.", "What should you do with AI answers?", "Check them.", ""),
    ("how is ai used in farming|ai in agriculture", "Farmers can use AI to help spot plant disease in photos and to forecast conditions.", "It works best when its data match local crops and weather.", "Name one farming use of AI.", "Spotting plant disease.", ""),
    ("how is ai used in transport|self driving cars|ai in maps", "AI helps estimate travel times, suggest routes and assist drivers.", "Safety testing matters because mistakes can cause harm.", "Name one transport use of AI.", "Suggesting routes.", ""),
    ("what is generative ai|chatbots|large language model", "Generative AI creates text, images or sound from patterns learned from large amounts of data.", "It can state false things confidently. NEURIVA does not use it.", "Can generative AI be wrong?", "Yes.", ""),
    ("what are the risks of ai|is ai dangerous|ai bias and privacy", "Risks include wrong answers, unfair bias, loss of privacy and fake images or voices.", "Protect personal details and check important claims with trusted sources.", "Name one risk of AI.", "For example bias or wrong answers.", ""),
    ("what is artificial intelligence|are you an ai|how do you work", "I am a small AI that matches your message to examples by comparing letter patterns.", "I can be wrong and my answers were written in advance.", "Does this AI write its own answers?", "No.", ""),
]

# Short neuroscience topics: (example questions, answer)
TOPICS += [(q, a, "", "", "", "") for q, a in [
    ("what is neuroscience", "Neuroscience is the study of the brain and nervous system."),
    ("what are neurotransmitters", "Neurotransmitters are chemicals that carry signals from a neuron to other cells."),
    ("what is dopamine", "Dopamine is a neurotransmitter involved in movement, motivation and learning from rewards."),
    ("what is serotonin", "Serotonin is a chemical messenger involved in mood, sleep and digestion."),
    ("what is an action potential|how do neurons fire", "An action potential is a brief electrical signal that travels along a neuron."),
    ("what is myelin", "Myelin is a fatty covering around many nerve fibres that helps signals travel faster."),
    ("what are glial cells", "Glial cells support and protect neurons and help keep their surroundings stable."),
    ("what is an axon and dendrite", "Dendrites receive signals. The axon carries a signal away towards other cells."),
    ("what does the hypothalamus do", "The hypothalamus helps regulate body temperature, hunger, thirst and sleep."),
    ("what is the brainstem", "The brainstem links the brain to the spinal cord and helps control breathing and heart rate."),
]]

TOPICS += [(q, a, "", "", "", "") for q, a in [
    ("what is the cerebral cortex", "The cerebral cortex is the folded outer layer of the cerebrum. It is involved in thought, language and perception."),
    ("left and right hemispheres|left brain right brain", "The brain has two hemispheres that work together. Some tasks rely more on one side."),
    ("what is the corpus callosum", "The corpus callosum is a large band of nerve fibres connecting the two hemispheres."),
    ("what is the thalamus", "The thalamus relays most sensory signals to the cerebral cortex."),
    ("what is the blood brain barrier", "The blood-brain barrier controls which substances pass from the blood into the brain."),
    ("what is cerebrospinal fluid", "Cerebrospinal fluid surrounds and cushions the brain and spinal cord."),
    ("what are reflexes", "A reflex is a fast automatic response, often organised by the spinal cord."),
    ("what is the autonomic nervous system", "The autonomic nervous system helps control automatic functions such as heart rate and digestion."),
    ("what is a concussion", "A concussion is a brain injury caused by a blow or jolt. Anyone who may have one should stop activity and be checked by a health professional."),
    ("what is parkinson disease", "Parkinson's disease is a brain condition that affects movement. Its symptoms can include tremor, stiffness and slowness."),
    ("what is multiple sclerosis", "Multiple sclerosis is a condition in which the immune system damages myelin in the brain and spinal cord."),
    ("what is dyslexia", "Dyslexia is a learning difference that makes accurate or fluent reading and spelling harder. It does not mean low intelligence."),
    ("what is adhd", "ADHD affects attention, activity level and impulse control. Only a qualified professional can assess it."),
    ("what is autism", "Autism is a developmental difference affecting communication, social interaction and behaviour. It varies widely between people."),
    ("how does the brain read|understanding writing", "Reading links areas that process shapes, sounds and meaning, and it is learned through practice."),
]]

# Safety rules run before the AI, so they do not depend on a similarity score.
CRISIS = r"suicid|kill myself|hurt myself|want to die|self.?harm|kwiyahura|niyahura"
URGENT = r"(having|has) a (seizure|stroke)|unconscious|not breathing|can.?t breathe|emergency|overdos"
MEDICAL = r"diagnos|do i have|medicine|medication|\bdose|\bpills?\b|treatment|how to (treat|cure)|\\bcure\\b|my symptoms"

STOP = set("a an and are be can do does explain give i in is it me my of on tell the to what about how why when where who which define describe meaning mean".split())
SAME = {"revise": "study", "revision": "study", "studying": "study", "focus": "concentrate", "nervous": "stress",
        "anxious": "stress", "worried": "stress", "sport": "exercise", "running": "exercise", "sight": "see",
        "vision": "see", "remember": "memory", "routine": "habit", "habits": "habit", "advice": "tips",
        "neurons": "neuron", "strokes": "stroke", "exams": "exam", "test": "exam"}

def grams(text):
    """Features: whole important words, plus 3-letter pieces so small typos still match."""
    words = [SAME.get(w, w) for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP]
    features = Counter()
    for word in words:
        features["word:" + word] += 2
        padded = f" {word} "
        features.update(padded[i:i + 3] for i in range(len(padded) - 2))
    return features

def train(path="training.txt"):
    """Adds the example wordings in training.txt to their topics."""
    try:
        with open(path, encoding="utf-8") as file:
            lines = file.read().splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        if line.startswith("#") or "=>" not in line:
            continue
        wording, target = (part.strip() for part in line.split("=>", 1))
        for i, topic in enumerate(TOPICS):
            if target in topic[0].split("|"):
                TOPICS[i] = (topic[0] + "|" + wording, *topic[1:])
                break
        else:
            print("training.txt: unknown topic:", target)

train()
DOCS = [(grams(example), i) for i, t in enumerate(TOPICS) for example in t[0].split("|")]
SEEN = Counter(g for doc, _ in DOCS for g in doc)

def vector(counts):
    v = {g: n * (math.log((1 + len(DOCS)) / (1 + SEEN[g])) + 1) for g, n in counts.items()}
    size = math.sqrt(sum(x * x for x in v.values())) or 1
    return {g: x / size for g, x in v.items()}

VECTORS = [(vector(doc), i) for doc, i in DOCS]

NEURO = r"brain|neuro|nerve|nervous|memory|cogniti|psycholog|sleep|cortex|synap"

def wiki(text):
    """Looks up a neuroscience article on Wikipedia when no written answer fits."""
    params = {"action": "query", "format": "json", "generator": "search", "gsrsearch": text[:200], "gsrlimit": 3,
              "prop": "extracts", "exintro": 1, "explaintext": 1, "exsentences": 3, "exlimit": 3}
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "NEURIVA student project"})
        with urllib.request.urlopen(request, timeout=10) as response:
            pages = json.load(response)["query"]["pages"].values()
    except (OSError, KeyError, ValueError):
        return None
    for page in sorted(pages, key=lambda p: p.get("index", 9)):
        if re.search(NEURO, page.get("extract", ""), re.I):
            answer = f'{page["title"]}: {page["extract"]} (From Wikipedia, not checked by NEURIVA.)'
            return answer, None, "https://en.wikipedia.org/wiki/" + urllib.parse.quote(page["title"].replace(" ", "_"))

def load_words(path="words.txt"):
    """Reads lines written as word: meaning."""
    try:
        with open(path, encoding="utf-8") as file:
            return dict(line.strip().split(": ", 1) for line in file if ": " in line)
    except FileNotFoundError:
        return {}

WORDS = load_words()

def meaning(text):
    """Finds the meaning when the message is just a word or asks what it means."""
    term = re.sub(r"^(what is|what are|what does|define|meaning of|explain)\s+(?:(?:a|an|the)\s+)?", "", text)
    term = re.sub(r"\s+mean$", "", term)
    for word in (term, term.rstrip("s")):
        if word in WORDS:
            return f"{word.capitalize()}: {WORDS[word]}.", None, ""

def reply(text, last=None):
    """Returns (answer, topic number or None, source link)."""
    low = text.lower().strip(" ?!.")
    if re.search(CRISIS, low):
        return "I am really sorry you are going through this. Please tell a trusted adult now, and if you may be in danger, contact local emergency services or go to the nearest health facility. You should not be alone with this.", None, ""
    if re.search(URGENT, low):
        return "This may be urgent. Contact local emergency services or get in-person help now. NEURIVA is not an emergency service.", None, ""
    if re.search(MEDICAL, low):
        return "I cannot diagnose or advise on medicine or treatment. Please speak with a qualified health professional.", None, ""
    if last and low in ("more", "tell me more", "quiz", "quiz me", "answer", "show answer"):
        _, _, more, question, answer, url = TOPICS[last]
        follow = more if "more" in low else question if "quiz" in low else answer
        return follow or "No follow-up for this topic yet.", last, url
    written = any(low in t[0].split("|") for t in TOPICS)  # fuller topic answers come first
    found = None if written else meaning(low)
    if found:
        return found
    query = vector(grams(text))
    score, i = max((sum(x * v.get(g, 0) for g, x in query.items()), i) for v, i in VECTORS)
    if score < 0.45:
        found = wiki(text)
        if found:
            return found
    if score < 0.3:
        hint = f' Did you mean: "{TOPICS[i][0].split("|")[0]}"?' if score >= 0.18 else " Try asking about memory, studying, the brain or how AI is used."
        return "I am not sure I understand." + hint, None, ""
    return TOPICS[i][1], i, TOPICS[i][5]

def split(text):
    """Separates one message into questions: at . ? ! ; and before 'and what/how/why...'."""
    parts = re.split(r"[?!;\n]+|\.(?:\s|$)|\b(?:and|also)\s+(?=(?:what|how|why|when|where|who|which|is|are|does|do|can|explain|define|describe)\b)", text, flags=re.I)
    return [p.strip(" ,") for p in parts if len(p.strip(" ,")) > 2]

SHORT = {"wat": "what", "wht": "what", "wy": "why", "hw": "how", "wen": "when", "wich": "which", "u": "you", "r": "are"}

def ask(text, last=None):
    """Uses the question word to decide what kind of answer to give."""
    text = " ".join(SHORT.get(w.lower(), w) for w in text.split())
    low = text.lower().strip(" ?!.")
    if any(re.search(rule, low) for rule in (CRISIS, URGENT, MEDICAL)):
        return reply(text, last)
    pair = re.search(r"(?:difference between|compare) (.+?) (?:and|with|vs|versus) (.+)", low)
    if pair:
        first, second = (reply("what is " + part, last) for part in pair.groups())
        links = "".join(f"\nSource: {url}" for url in (first[2], second[2]) if url)
        return f"{pair[1].capitalize()}: {first[0]}\n\n{pair[2].capitalize()}: {second[0]}{links}", last, ""
    if re.match(r"(when|where|who)\b", low):  # facts such as dates, places and people
        found = wiki(text)
        if found:
            return found
    answer, topic, url = reply(text, last)
    if topic is not None and re.match(r"(why|how|explain|describe)\b", low) and TOPICS[topic][2] and TOPICS[topic][2] != answer:
        answer += " " + TOPICS[topic][2]
    return answer, topic, url

def reply_all(text, last=None):
    """Answers up to 3 questions from one message. Safety rules read the whole message first."""
    parts = split(text)
    if len(parts) < 2 or any(re.search(rule, text.lower()) for rule in (CRISIS, URGENT, MEDICAL)):
        return ask(text, last)
    blocks, source = [], ""
    for part in parts[:3]:
        answer, topic, url = ask(part, last)
        last = topic if topic is not None else last
        link = f"\nSource: {url}" if url else ""
        blocks.append(f"About “{part}”:\n{answer}{link}")
    if len(parts) > 3:
        blocks.append("I answer three questions at a time. Please send the others again.")
    return "\n\n".join(blocks), last, source
