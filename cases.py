"""Builds cases: a 110-document archive, new mysteries, and a solver that checks them."""
import copy
import json
import random
from datetime import date, timedelta
from pathlib import Path

ARCHIVE_SIZE = 110
SWAP_MINUTES = 10

THEMES = [
    dict(item="a hand-painted 1887 botanical plate", short="plate", place="Verma Print Gallery", street="Banyan Road",
         flaw="ink blot under the signature", material="One sheet of aged cotton rag paper, green pigment, tea-stain finish", parcel="a flat portfolio case"),
    dict(item="a 1924 concert violin", short="violin", place="Saptak Music House", street="Temple Tree Avenue",
         flaw="scratch beside the left sound hole", material="One unfinished violin body, amber varnish, ageing stain", parcel="a padded instrument case"),
    dict(item="a silver 1902 railway watch", short="watch", place="Marine Clock Museum", street="Harbour Street",
         flaw="dent above the winding crown", material="One blank silver watch case, engraving tool, tarnishing solution", parcel="a small padded box"),
    dict(item="an ivory-white 1890 chess queen", short="chess queen", place="Rook House Collection", street="Old Mint Road",
         flaw="chip on the crown", material="Casting resin, bone-white dye, antique wax", parcel="a small wooden box"),
    dict(item="a hand-lettered 1931 film poster", short="poster", place="Regal Cinema Archive", street="Projector Lane",
         flaw="torn upper right corner", material="One large sheet of vintage poster stock, red screen ink, ageing spray", parcel="a long poster tube"),
    dict(item="a glazed 1915 studio vase", short="vase", place="Kiln Street Ceramics", street="Kiln Street",
         flaw="hairline crack near the base", material="White stoneware clay, blue glaze, crackle finish", parcel="a round hat box"),
]
NAMES = ["Asha Menon", "Rohan Bose", "Leela Nair", "Kabir Anand", "Tara Joshi", "Imran Shaikh", "Nisha Dutta", "Arjun Pillai",
         "Maya Fernandes", "Sameer Kulkarni", "Zoya Mirza", "Vikram Sethna", "Ira Chatterjee", "Neel Gokhale", "Priya Lobo"]
ROLES = [("manager", "Precise, protective of the collection, irritated by sloppy questions."),
         ("restorer", "Charming and talkative. Over-explains when nervous."),
         ("visiting researcher", "Polite and easily flustered."),
         ("archivist", "Dry, literal, answers exactly what was asked."),
         ("events assistant", "Cheerful, dramatic, fond of gossip."),
         ("accounts clerk", "Impatient, blunt, always checking the time.")]
MOTIVES = [("Loan reminder email", "Final reminder: your overdue loan of Rs 4,00,000 must be repaid within two days.", "I have an overdue loan of Rs 4,00,000.", "I have a loan. Lots of people have loans."),
           ("Email from a private buyer", "I will pay Rs 6,00,000 in cash for the piece we discussed. No questions asked. Bring it this week.", "A private buyer offered me Rs 6,00,000.", "People email me offers all the time. I never replied."),
           ("Rent arrears notice", "You are five months behind on rent. Pay Rs 1,50,000 within three days or leave the flat.", "I owe five months of rent and may lose my flat.", "I'm behind on rent. That doesn't make me a thief.")]
ALIBIS = [("a video interview with a rival", "Interview confirmation email", "Thank you for attending your video interview. You were on camera with our panel throughout", "I was interviewing for another job, on camera. Please don't tell the others."),
          ("an open-mic comedy night", "Open-mic running order", "Confirmed performer and host for the night, on stage or at the host's table throughout", "I was hosting a comedy night. Nobody at work knows I do stand-up."),
          ("a beginners' dance class", "Dance class register", "Signed in and present for the full class, confirmed by the instructor", "I was at a dance class. I'm terrible at it, so I kept it quiet.")]
WITNESSES = [("Savitri Amma", "tea seller across the street", "Warm, chatty, unimpressed by detectives. Compares everything to tea."),
             ("Old Bashir", "night guard next door", "Slow, solemn and proud of his eyesight, which is not good."),
             ("Dolly Pinto", "flower seller on the corner", "Theatrical. Treats every small thing as a scandal."),
             ("Mr. Raghavan", "newspaper vendor by the gate", "Speaks in headlines. Grumbles about the weather.")]
VISITS = ["for a personal blog", "for a thesis", "to make a surprise gift print"]


def clock(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def minutes(text):
    hours, mins = text.split(":")
    return int(hours) * 60 + int(mins)


def day(d):
    return f"{d.day} {d.strftime('%B')}"


def make_witness(rng, short, parcel):
    """An honest bystander. Knows useful things but never saw a face, so documents still decide the case."""
    name, role, persona = rng.choice(WITNESSES)

    def mem(n, topic, truth, says):
        return dict(id=f"W{n}", topic=topic, truth=truth, says=says, unlock=[], admits="", secret=False)
    return dict(id="witness", name=name, role=role, persona=f"{role.capitalize()}. {persona}", witness=True,
                goal="Help the detective with what you noticed. You never saw a face and must not guess who it was.",
                deflect="I only know what passes in front of me. Ask me what I saw that night.",
                memories=[
                    mem(1, "see saw notice last night evening where cab car taxi street", "I saw a cab stop during the power cut. I did not see the passenger's face.", "A cab stopped just as the lights went out. Too dark to see a face, but cabs give receipts, no?"),
                    mem(2, "carrying parcel bag box tube leave left hold", f"The person came out later carrying {parcel}.", f"Whoever it was came out later with {parcel}. Held it like a baby."),
                    mem(3, "power cut lights dark electricity camera", "The whole street went dark for a while. Notices had gone out days before.", "Whole street went black. We all had a notice about it days before."),
                    mem(4, "staff people trust opinion who suspect stole", f"I do not know who took the {short}.", "They all say good morning to me. I won't guess at names. Look at who was where."),
                    mem(5, "entry card door borrow key", "I often see the staff borrowing each other's cards.", "Those cards? They pass them around like sugar. A name on a card means nothing.")])


# ---------- Filler documents: plausible, harmless, and close to the real clues ----------

def fillers(ctx, rng, count):
    """Everything here is dated before the crime, so it can mislead a search but not the logic."""
    people, place, street, crime = ctx["people"], ctx["place"], ctx["street"], ctx["date"]
    streets = ["Station Road", "Lake View", "Mill Corner", "College Street", "Garden Reach", "Fort Circle"]
    goods = ["display labels", "bubble wrap", "cotton gloves", "printer paper", "light bulbs", "packing tape", "cardboard boxes", "archive folders", "brass screws", "wood glue"]
    things = ["a framed etching", "an old ledger", "a brass compass", "a box of postcards", "a carved bookend", "a signed programme", "a family album", "a tin globe"]
    customers = ["Mrs. Dalal", "Mr. Fonseca", "Ms. Rahman", "Mr. Tandon", "Mrs. Pereira", "Dr. Ghosh"]
    out, turn = [], 0

    def door(p, d, t):
        order = list(range(1, 4))
        return "Door entry log", f"Back door card reader. {day(d)}. " + " ".join(
            f"{clock(t + 7 * i)} IN, card 0{c} ({people[c - 1]})." for i, c in enumerate(order)) + f" {clock(1080 + t % 60)} all staff out, door locked. No entries overnight."

    kinds = [
        door, door,
        lambda p, d, t: ("Cab receipt", f"CityCab, {day(d)}. Passenger: {p}. Picked up at {rng.choice(streets)}, {clock(t)}. Dropped at {rng.choice(streets)}, {clock(t + 18)}. No luggage."),
        lambda p, d, t: ("Cafe receipt", f"{rng.choice(['Corner Tea Stall', 'Blue Kettle Cafe', 'Station Canteen'])}, {day(d)}, {clock(t)}. {rng.randint(2, 5)} teas, {rng.randint(2, 5)} samosas. Paid in cash by {p}."),
        lambda p, d, t: ("Supply invoice", f"Office Mart, {day(d)}. Customer: {place}, billed to the business account. {rng.randint(2, 30)} x {rng.choice(goods)}, {rng.randint(2, 30)} x {rng.choice(goods)}."),
        lambda p, d, t: ("Staff chat", f"{day(d)}, {clock(t)}. {p}: " + rng.choice(["Has anyone seen the big scissors?", "Whose turn is it to order lunch?", "The kettle is broken again.", "Can someone cover the front desk for an hour?", "Reminder: water the plants please.", "The printer is out of paper."]) + f" {rng.choice([q for q in people if q != p])}: " + rng.choice(["On it.", "Not me!", "Give me ten minutes.", "Top shelf, I think."])),
        lambda p, d, t: ("Customer enquiry", f"{day(d)}. {rng.choice(customers)} asks whether {place} would value {rng.choice(things)}. Reply drafted by {p}: please bring it in on a weekday."),
        lambda p, d, t: ("Delivery note", f"Swift Parcels, {day(d)}, {clock(t)}. One parcel for {place}, {street}: {rng.choice(things)}, on loan. Signed for by {p}."),
        lambda p, d, t: ("Service notice", f"{day(d)}. " + rng.choice(["Water supply", "Internet service", "Lift service", "Street parking"]) + f" near {street} will be interrupted from {clock(t)} to {clock(t + 60)}. Security systems are not affected."),
        lambda p, d, t: ("Photo file details", f"Photo from the {place} office camera. Taken {day(d)}, {clock(t)}. Shows {rng.choice(things)} on the work table. Photographer: {p}."),
        lambda p, d, t: ("Staff rota", f"Week of {day(d)}. Front desk: {p}, {clock(t)} to {clock(t + 240)}. Store room tidy: {rng.choice(people)}."),
        lambda p, d, t: ("Visitor count", f"{day(d)}. {rng.randint(8, 90)} visitors, {rng.randint(1, 9)} group bookings. Counted by {p}. Busiest hour began at {clock(t)}."),
        lambda p, d, t: ("Appraisal note", f"{day(d)}. {rng.choice(things).capitalize()} examined and found genuine. Suggested insurance value Rs {rng.randint(5, 60)},000. Filed by {p}."),
        lambda p, d, t: ("Lost property slip", f"{day(d)}, {clock(t)}. Found near the entrance: {rng.choice(['one umbrella', 'reading glasses', 'a blue scarf', 'a water bottle', 'a child' + chr(39) + 's hat'])}. Handed to {p}."),
        lambda p, d, t: ("Bank message", f"{day(d)}. Dear {p}, your card payment of Rs {rng.randint(120, 1900)} at {rng.choice(['City Grocers', 'Metro Pharmacy', 'Page One Books'])} was successful."),
        lambda p, d, t: ("Event email", f"{day(d)}. To all staff from {p}: the evening talk on {rng.choice(['old trade routes', 'caring for paper', 'city legends', 'early photography'])} starts at {clock(1080 + t % 60)}. Chairs need setting out."),
    ]
    while len(out) < count:
        d = crime - timedelta(days=rng.randint(2, 26))
        title, text = kinds[turn % len(kinds)](rng.choice(people), d, rng.randint(530, 1000))
        turn += 1
        repeat = any(text == o["text"] or (title == "Door entry log" and o["title"] == f"{title}, {day(d)}") for o in out)
        if not repeat:
            out.append({"id": f"X{len(out)}", "title": f"{title}, {day(d)}", "text": text})
    return out


def assemble(case, seed, size=ARCHIVE_SIZE):
    """Hide the clues among filler documents and give everything a shuffled id."""
    case, rng = copy.deepcopy(case), random.Random(seed)
    if not any(s.get("witness") for s in case["suspects"]):
        case["suspects"].append(make_witness(random.Random(seed), case["context"]["short"], case["context"]["parcel"]))
    ctx = {**case["context"], "date": date.fromisoformat(case["context"]["date"])}
    docs = case["documents"] + fillers(ctx, rng, size - len(case["documents"]))
    rng.shuffle(docs)
    ids = {d["id"]: f"D{n:03d}" for n, d in enumerate(docs, 1)}
    case["clue_ids"] = {d["id"]: ids[d["id"]] for d in case["documents"]}
    for d in docs:
        d["id"] = ids[d["id"]]
    case["documents"] = docs
    for s in case["suspects"]:
        for m in s["memories"]:
            m["unlock"] = [ids[i] for i in m["unlock"]]
    proof = case["solution"]["proof"]
    case["solution"]["proof"] = {claim: [ids[i] for i in found] for claim, found in proof.items()}
    return case


def load_first_case(size=ARCHIVE_SIZE):
    path = Path(__file__).with_name("case_01.json")
    return assemble(json.loads(path.read_text(encoding="utf-8")), seed=1911, size=size)


# ---------- Solver: works only from facts stated in the documents ----------

def solve(case):
    """Return every suspect who could have done it. A fair case has exactly one."""
    facts = [f for d in case["documents"] for f in d.get("facts", [])]

    def pick(kind):
        return [f for f in facts if f["type"] == kind]

    last_genuine = max(minutes(f["at"]) for f in pick("genuine"))
    holder = {f["card"]: f["person"] for f in pick("card_lent")}
    suspects = set()
    for visit in pick("door"):
        start, end = max(minutes(visit["in"]), last_genuine), minutes(visit["out"])
        if end - start < SWAP_MINUTES:
            continue
        person = holder.get(visit["card"], visit["owner"])
        elsewhere = any(f["person"] == person and minutes(f["from"]) < end and minutes(f["to"]) > start for f in pick("elsewhere"))
        if not elsewhere:
            suspects.add(person)
    return suspects


# ---------- Case writer ----------

THEME_KEYS = {"item": 60, "short": 20, "place": 40, "street": 30, "flaw": 60, "material": 110, "parcel": 40}


def write_theme(llm, attempts=3):
    """Writer agent: an LLM invents the setting. Code validates it and sends problems back."""
    problem = ""
    for _ in range(attempts):
        prompt = ("Invent a setting for a detective game about a valuable object swapped for a copy. Do not use real brands or people.\n"
                  "Answer with one JSON object with exactly these keys, following this example's style:\n"
                  + json.dumps(random.choice(THEMES)) + "\nChoose a very different object, place and street." + problem)
        try:
            text = llm(prompt)
            theme = json.loads(text[text.index("{"): text.rindex("}") + 1])
            bad = [k for k, limit in THEME_KEYS.items() if not isinstance(theme.get(k), str) or not 3 <= len(theme[k].strip()) <= limit]
            if not bad and theme["item"].lower().startswith(("a ", "an ")):
                return {k: theme[k].strip().rstrip(".") for k in THEME_KEYS}
            problem = f"\nYour last answer had missing or badly sized values: {bad or 'item must start with a or an'}."
        except (ValueError, AttributeError, TypeError):
            problem = "\nYour last answer was not valid JSON."
    return None


def draft_case(rng, theme):
    t = theme
    names, roles = rng.sample(NAMES, 3), rng.sample(ROLES, 3)
    culprit, owner, visitor = names
    motive, alibi, reason = rng.choice(MOTIVES), rng.choice(ALIBIS), rng.choice(VISITS)
    crime = date(2026, rng.randint(2, 11), rng.randint(5, 27))
    today, morning, bought = day(crime), day(crime + timedelta(days=1)), day(crime - timedelta(days=rng.randint(8, 14)))
    # Times are drawn loosely on purpose: the solver throws out drafts that do not work.
    close = rng.choice([1140, 1170, 1200])
    v_in = close + rng.randint(20, 45)
    photo = v_in + rng.randint(3, 14)
    v_out = photo + rng.randint(1, 12)
    drop = v_out + rng.randint(8, 25)
    c_in = drop + rng.randint(2, 5)
    c_out = c_in + rng.randint(7, 16)
    leave = c_out + rng.randint(4, 9)
    a_from, a_to = c_in - rng.randint(5, 30), c_out + rng.randint(5, 40)
    first = {n: n.split()[0] for n in names}
    cards = dict(zip(rng.sample(names, 3), ("01", "02", "03")))
    people = sorted(names, key=cards.get)
    cu, ow, vi = first[culprit], first[owner], first[visitor]
    docs = [
        dict(id="report", title=f"Appraiser's report, {morning}", facts=[dict(type="genuine", at=clock(close - 60))],
             events=[dict(t=clock(close - 60), label=f"Appraiser confirms the {t['short']} is real")],
             text=f"{today}, {clock(close - 60)}: the {t['short']} was examined in its display case and confirmed genuine. Note the {t['flaw']}. {morning}, 09:40: the {t['short']} in the case is a skilled copy, without the {t['flaw']}. The display case is screwed shut. Swapping the contents takes at least ten minutes."),
        dict(id="door", title=f"Door entry log, {today}",
             facts=[dict(type="door", card=cards[visitor], owner=visitor, **{"in": clock(v_in), "out": clock(v_out)}),
                    dict(type="door", card=cards[owner], owner=owner, **{"in": clock(c_in), "out": clock(c_out)})],
             events=[dict(t=clock(v_in), label=f"{vi}'s card opens the door"), dict(t=clock(v_out), label=f"{vi}'s card leaves"),
                     dict(t=clock(c_in), label=f"{ow}'s card opens the door"), dict(t=clock(c_out), label=f"{ow}'s card leaves")],
             text=f"Back door card reader, battery powered, {today}. {clock(close + 1)} all staff out, door locked. {clock(v_in)} IN, card {cards[visitor]} ({visitor}). {clock(v_out)} OUT, card {cards[visitor]}. {clock(c_in)} IN, card {cards[owner]} ({owner}). {clock(c_out)} OUT, card {cards[owner]}. No other entries until 08:55 on {morning}."),
        dict(id="chat", title=f"Staff chat, {today}", facts=[dict(type="card_lent", card=cards[owner], person=culprit)],
             events=[dict(t=clock(close - 2), label=f"{cu} still has {ow}'s card")],
             text=f"{today}. {cu}, 16:47: I left my entry card at home, can I borrow yours for the store room? {ow}, 16:48: Sure, it's on my desk. {ow}, {clock(close - 5)}: Do you still have my card? {cu}, {clock(close - 2)}: Yes, sorry! I'll return it tomorrow."),
        dict(id="alibi", title=f"{alibi[1]}, {today}", facts=[{"type": "elsewhere", "person": owner, "from": clock(a_from), "to": clock(a_to)}],
             events=[dict(t=clock(a_from), label=f"{ow} is seen elsewhere until {clock(a_to)}")],
             text=f"{owner}, {today}, {clock(a_from)} to {clock(a_to)}. {alibi[2]}. Venue is 7 km from {t['street']}."),
        dict(id="cab", title=f"Cab receipt, {today}", facts=[], events=[dict(t=clock(drop), label=f"Cab drops {cu} at {t['street']}"), dict(t=clock(leave), label=f"Cab collects {cu}")],
             text=f"CityCab, {today}. Passenger: {culprit}. Trip 1: dropped at {t['street']}, {clock(drop)}. Trip 2: picked up at {t['street']}, {clock(leave)}. Driver's note: passenger carrying {t['parcel']}."),
        dict(id="invoice", title=f"Craft supply invoice, {bought}", facts=[], events=[], text=f"Paper and Pigment Supplies, {bought}. Customer: {culprit}, personal account, not billed to {t['place']}. {t['material']}."),
        dict(id="motive", title=f"{motive[0]}, {day(crime - timedelta(days=2))}", facts=[], events=[], text=f"To {culprit}, {day(crime - timedelta(days=2))}. {motive[1]}"),
        dict(id="photo", title=f"Photo file details, {today}", facts=[dict(type="genuine", at=clock(photo))], events=[dict(t=clock(photo), label=f"{vi}'s photo shows the real {t['short']}")],
             text=f"Photo found on {visitor}'s phone. Taken {today}, {clock(photo)}, inside {t['place']}. Shows the {t['short']} in its closed display case. The {t['flaw']} is clearly visible."),
        dict(id="power", title=f"Power cut notice, {today}", facts=[], events=[dict(t=clock(drop + 1), label="Power cut begins, cameras go off")],
             text=f"Electricity board. Planned power cut, {t['street']} area, {today}, {clock(drop + 1)} to {clock(c_out + 2)}. Security cameras without a battery will not record. Emailed to all staff three days earlier."),
    ]

    def mem(topic, truth, says, unlock=(), admits="", secret=False):
        return dict(id="", topic=topic, truth=truth, says=says, unlock=list(unlock), admits=admits, secret=secret)

    where = "where were you last night evening alibi "
    minds = {
        culprit: dict(goal=f"Avoid being caught. Steer suspicion towards {visitor}, without inventing evidence.", deflect="I honestly can't help you there. Ask the others.", memories=[
            mem(where + "home cab " + t["street"], f"I took a cab to {t['place']}, went in during the power cut and swapped the {t['short']}.", "At home all evening. I made dinner and slept early.", ["cab"], f"All right, I went back to {t['street']}. I had left some tools behind. That isn't a crime."),
            mem(f"entry card borrow {ow} key door access", f"I kept {owner}'s entry card so the log would show the wrong name.", "I have my own card. Check the log, I'm not on it.", ["chat"], f"Yes, I borrowed {ow}'s card. I forgot to give it back, that's all."),
            mem("copy fake forge material supplies invoice make", f"I made the copy with supplies I bought on {bought}.", "A copy that good takes weeks. I wouldn't know who could do it.", ["invoice"], "Those supplies were for practice. It proves nothing."),
            mem("money debt offer financial trouble buyer rent loan", motive[2], "Money? I get by, same as anyone.", ["motive"], motive[3]),
            mem("power cut camera electricity notice", "I chose that night because the cameras would be off.", "There was a power cut? First I've heard of it.", ["power"], "Right, the staff email. I must have skimmed it."),
            mem("carrying parcel case box tube bag driver", f"The real {t['short']} was inside what I carried to the cab.", "I'm always carrying something for work. It was nothing special.", secret=True),
            mem(f"{visitor} relationship trust opinion suspect", f"I want {visitor} to be blamed.", f"{vi} could not stop staring at that {t['short']}. I'd ask where {vi} was.")]),
        owner: dict(goal="Help solve the theft, but hide where you really were.", deflect="I don't see what that has to do with it.", memories=[
            mem(where + "out", f"I was at {alibi[0]}.", "I was out. My evenings are my own business.", ["alibi"], alibi[3]),
            mem("entry card key door access log borrow", f"{culprit} borrowed my entry card that afternoon and did not return it.", "My card? I didn't have it that night. I should have reported that.", ["door", "chat"], f"{cu} borrowed my card that afternoon and promised to return it the next day."),
            mem("discover fake copy morning found", f"I noticed the {t['flaw']} was missing.", f"I opened up at 08:55 and something looked wrong. The {t['flaw']} was gone."),
            mem(f"{visitor} relationship trust opinion", f"I told {visitor} not to take photographs.", f"{vi} is harmless but pushy. I said no photographs, twice."),
            mem(f"{culprit} relationship trust opinion money", f"{culprit} has seemed worried lately.", f"{cu} is good at the job, but has been distracted all month.")]),
        visitor: dict(goal=f"Help, but hide that you went back to photograph the {t['short']} without permission.", deflect="I'm sorry, I really don't know.", memories=[
            mem(where + "return entry card door", f"I went back at {clock(v_in)} and photographed the {t['short']} without permission.", "I, um, went for a walk after closing. Nowhere special.", ["door", "photo"], f"I went back in to take a photo {reason}. Only a photo! The {t['short']} was still there when I left."),
            mem("photo photograph phone picture camera permission", f"My photo at {clock(photo)} shows the {t['flaw']}.", "Photographs aren't allowed. I know the rule.", ["photo"], f"Yes, that's my photo. You can see the {t['flaw']}, so it was the real one."),
            mem(f"{culprit} relationship trust opinion measuring", f"I saw {culprit} measuring the {t['short']} last week.", f"{cu} was measuring the {t['short']} last week, for the insurance form apparently."),
            mem(f"{owner} relationship trust opinion", f"{owner} is strict but honest.", f"{ow} is strict, but loves that place.")]),
    }
    suspects = []
    for n, (role, persona) in zip(names, roles):
        mind = minds[n]
        for i, m in enumerate(mind["memories"], 1):
            m["id"] = f"{first[n][0]}{i}"
        suspects.append(dict(id=first[n].lower(), name=n, role=role, persona=f"{role.capitalize()}. {persona}", **mind))
    rng.shuffle(suspects)
    listed = ", ".join(f"{s['name']} ({s['role']})" for s in suspects)
    return dict(
        title=f"The {t['short'].title()} on {t['street']}", max_questions=20,
        context=dict(people=people, place=t["place"], street=t["street"], date=crime.isoformat(), short=t["short"], parcel=t["parcel"]),
        intro=f"{t['place']}, {t['street']}. On the morning of {morning}, {t['item']} was found to be a fake. An appraiser had confirmed the real one at {clock(close - 60)} the evening before. The doors were locked at {clock(close + 1)}. Someone came back. Three people had a way in: {listed}.",
        documents=docs, suspects=suspects,
        solution=dict(culprit=first[culprit].lower(),
                      proof={f"{cu} was at the scene": ["cab"], f"{cu} had the card that opened the door": ["chat"], f"{cu} had a motive or the materials": ["invoice", "motive"]},
                      explanation=f"{culprit} made a copy, kept {ow}'s entry card and waited for the power cut. A cab brought {cu} to {t['street']} at {clock(drop)}. {ow}'s card opened the door from {clock(c_in)} to {clock(c_out)}, but {ow} was 7 km away. {vi}'s {clock(photo)} photo shows the real {t['short']}, and {vi} left too soon afterwards to have swapped it. {cu} left by cab at {clock(leave)}, carrying {t['parcel']}."))


def generate_case(seed=None, llm=None):
    """Draft, solve, repeat until exactly one suspect fits. Returns (case, drafts rejected)."""
    seed = random.randrange(10 ** 6) if seed is None else seed
    rng = random.Random(seed)
    theme = (write_theme(llm) if llm else None) or rng.choice(THEMES)
    rejected = 0
    while True:
        case = draft_case(rng, theme)
        culprit = next(s["name"] for s in case["suspects"] if s["id"] == case["solution"]["culprit"])
        if solve(case) == {culprit}:
            return assemble(case, seed), rejected
        rejected += 1
