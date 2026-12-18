import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app
import settings
from coach import ASK, FIX, MOST_FIXES, SKIP, closest, coach, short
from calls import QUESTIONS, REPLIES, REQUESTS, SITUATIONS, URGENT
from explain import explain
from local import LOCAL
from look import render
from phrases import _bare, clean, review, suggest
from progress import Progress, lesson_key
from terms import ABOUT, BETTER_WORDS, PLAIN


def line(text):
    s = suggest(text)
    return s.line if s else None


class Case(unittest.TestCase):
    def check(self, cases):
        for said, want in cases:
            with self.subTest(said):
                self.assertEqual(line(said), want)


class PlayerReports(Case):
    """Real calls that went wrong when a player tried the app."""

    def test_calls_from_the_screenshots(self):
        self.check([
            ("Enemy sniper, oh my god, oh my god, I got killed.", "I'm down! Enemy sniper!"),
            ("Enemy on my body.", "Contact! Enemy on my body!"),
            ("Hello guys, I think there is an enemy in my body, 300 degrees west.",
             "Contact, bearing three zero zero! Enemy on my body!"),
            ("Too many people coming from southeast, and there is a tank with them.",
             "Contact south-east! Tank with multiple infantry!"),
            ("Too many people coming from south-east and with them.", "Contact south-east! Multiple infantry!"),
            ("I'm getting shots, I'm getting shots. Too many people from 2.30.",
             "Taking fire from bearing two three zero! Multiple infantry!"),
            ("I got killed", "I'm down!"), ("I get killed, oh my god.", "I'm down!"),
            ("Enemy tank on the right.", "Contact right! Tank!"),
            ("Um I got enemies on my back uh behind me at north east with enemy tank.",
             "Contact north-east, behind us! Tank with infantry!"),
        ])

    def test_attacks_on_our_people(self):
        self.check([
            ("A fighter jet is killing our friends at 300 metres on H4.",
             "Contact! Jet, three hundred metres, grid H4! Friendlies under fire!"),
            ("enemy tank is shooting our squad from the north", "Contact north! Tank! Friendlies under fire!"),
            ("they are attacking our hab", "Contact! They're hitting our HAB!"),
            ("a tank destroyed our logi", "Contact! Tank! They took out our logi!"),
            ("who is killing our guys", "Where's that fire coming from?"),
            ("you are shooting our guys", "Cease fire! Cease fire! Friendlies!"),
        ])

    def test_grids_without_the_word_grid(self):
        self.check([
            ("enemy hab on H4", "Enemy HAB, grid H4!"),
            ("enemy tank at h4 keypad 3", "Contact! Tank, grid H4, keypad 3!"),
            ("we need a logi in D7", "Need a logi run at grid D7, over."),
        ])
        self.assertIsNone(suggest("I have an M4 and a G3"))

    def test_both_directions_are_kept(self):
        self.check([
            ("enemy tank on the left, bearing 240", "Contact, bearing two four zero, on the left! Tank!"),
            ("taking fire from the west, on our right", "Taking fire from the west, on the right!"),
            ("enemies in a tank to the north", "Contact north! Tank!"),
            ("enemy tank to the north", "Contact north! Tank!"),
        ])


class Contacts(Case):
    def test_contacts(self):
        self.check([
            ("Uh guys, I think there's a BTR, like north-east, maybe 300 meters.", "Contact north-east! BTR, three hundred metres!"),
            ("There is a B.T.R. north east three hundred meters", "Contact north-east! BTR, three hundred metres!"),
            ("Guys, I think there's ABTR, like northeast, maybe 300 metres.", "Contact north-east! BTR, three hundred metres!"),
            ("enemy tank bearing two four zero", "Contact, bearing two four zero! Tank!"),
            ("T seventy two bearing two four zero", "Contact, bearing two four zero! T-72!"),
            ("I see two guys to the west", "Contact west! Two infantry!"),
            ("Enemy infantry at delta seven keypad three", "Contact! Infantry, grid Delta 7, keypad 3!"),
            ("enemies behind us", "Contact rear!"), ("sniper on the roof", "Contact! Sniper on the roof!"),
            ("two guys on the roof", "Contact! Two infantry on the roof!"),
            ("there is an enemy behind that wall", "Contact! Enemy behind that wall!"),
            ("they are shooting at us from the south", "Taking fire from the south!"),
            ("we got the tank, it's destroyed", "Tank destroyed!"),
            ("two tanks and infantry at 12 o'clock", "Contact, twelve o'clock! Two tanks with infantry!"),
        ])

    def test_never_invents_a_contact(self):
        for said in ("There's no enemy tank to the north.", "Is there a BTR north?", "Where is the enemy HAB?",
                     "Our BTR is moving north", "friendly tank coming from the east", "I got the logi",
                     "Command, this is squad one, we are pushing the east flag now", "my friend is coming home from the east",
                     "Defend the hab, they're coming from the west", "West side is clear", "We're taking the logi north",
                     "Guys, I'm 300 metres north of you", "I had a car accident in the west last year",
                     "we need a tank to the north, 300 metres", "there's someone in the house"):
            with self.subTest(said):
                s = suggest(said)
                for option in s.options if s else []:
                    self.assertFalse(option.startswith(("Contact", "Eyes on", "Taking fire")), option)

    def test_doubt_is_kept(self):
        for option in suggest("There might be a tank to the south, not sure").options:
            self.assertIn("ossible tank", option)

    def test_friendly(self):
        self.check([("that's a friendly tank coming from the east", "Friendly tank to the east.")])


class Misheard(Case):
    def test_squad_words_the_speech_model_gets_wrong(self):
        self.check([
            ("Elements on the right.", "Contact right!"), ("Enemy is on the right.", "Contact right!"),
            ("We need a Loki at the hab.", "Need a logi run at the HAB, over."), ("Over and of.", "Out."),
            ("Enemy have on grid Delta 7 Keypad 3.", "Enemy HAB, grid Delta 7, keypad 3!"),
            ("There's a fog to the west 200 meters.", "FOB to the west, two hundred metres!"),
        ])

    def test_ordinary_words_are_not_changed(self):
        self.assertIsNone(suggest("There are some nice elements here"))
        self.assertIsNone(suggest("We have on the left"))


class Replies(Case):
    def test_replies(self):
        self.check([
            ("Can you repeat that?", "Say again, over."), ("What did you say?", "Say again, over."),
            ("Over and out.", "Out."), ("Yeah okay, I'll do it.", "Wilco."), ("Roger wilco", "Wilco."),
            ("Okay got it.", "Roger."), ("Hold on a second", "Wait one."), ("Can you hear me?", "Radio check, over."),
            ("Never mind.", "Disregard my last."), ("Yeah.", "Affirmative."), ("Nope", "Negative."),
        ])

    def test_silent_when_already_right(self):
        for said in ("Roger.", "Say again, over.", "Wilco", "Contact. North-east, BTR, 300 metres.", "Wait one",
                     "Affirmative.", "Move to the north ridge.", "Need ammo!", "Contact right! Tank!"):
            with self.subTest(said):
                self.assertEqual(review(said), ("good", None))
        for said in ("", "..."):
            self.assertEqual(review(said), ("unclear", None))


class Situations(Case):
    def test_requests(self):
        self.check([
            ("Hey can someone please bring me some ammo?", "Need ammo!"),
            ("We need a medic on the hill", "Medic! Need a medic on the hill!"),
            ("can we get a logi at echo five", "Need a logi run at grid Echo 5, over."),
            ("we need mortars on delta 7 keypad 2", "Fire mission at grid Delta 7, keypad 2, over."),
            ("I'm down", "I'm hit! Need a medic!"),
        ])

    def test_not_a_request(self):
        for said in ("We don't need a medic anymore", "I'm going to get the logi and bring it back to main",
                     "where is the mortar coming from", "we need to kill the mortars", "get out of the smoke"):
            with self.subTest(said):
                self.assertNotRegex(line(said) or "", "Need|Fire mission|Request")

    def test_statements_are_not_made_from_other_meanings(self):
        self.check([("Put a rally down behind that house please", "Get a rally down behind that house!"),
                    ("the hab is down", "We've lost the spawn! Get a new one up!")])
        self.assertNotIn("lost", line("Is the hab down?") or "")
        self.assertNotIn("pinned", (line("we're not pinned down") or "").lower())

    def test_more_situations(self):
        self.check([
            ("I'm reloading", "Reloading! Cover me!"), ("stop shooting me I'm friendly", "Cease fire! Cease fire! Friendlies!"),
            ("grenade!", "Grenade! Get down!"), ("follow me guys", "On me!"), ("watch our back", "Watch our six!"),
            ("Defend the hab, they're coming from the west", "Enemy pushing from the west! Defend the HAB!"),
            ("I hit the tank", "Good hit on the tank!"), ("there's someone in the house", "Movement in the house!"),
            ("I'm moving up", "Moving up now."), ("I don't see anyone", "No contact."),
        ])


class Places(Case):
    def test_the_side_of_something_is_not_our_side(self):
        self.check([
            ("I think there is two hundred people on the right side of the river.",
             "Contact! Two hundred infantry on the right side of the river!"),
            ("enemy tank on the other side of the bridge", "Contact! Tank on the other side of the bridge!"),
            ("sniper to the left of the house", "Contact! Sniper to the left of the house!"),
            ("they're on the north side of the flag", "Contact! Enemy on the north side of the flag!"),
            ("there is no one on the right side of the river", "No contact on the right side of the river."),
            ("enemy bearing 240 infantry", "Contact, bearing two four zero! Infantry!"),
        ])
        for said in ("we are on the right side of the river", "is anyone on the right side of the river", "I have 2000 hours in this game"):
            self.assertIsNone(suggest(said), said)


class SpokenNumbers(Case):
    def test_bearings_however_they_are_said(self):
        for said, right in (("one twenty", "one two zero"), ("one-twenty", "one two zero"), ("one two zero", "one two zero"), ("one hundred and twenty", "one two zero"),
                            ("120", "one two zero"), ("1 20", "one two zero"), ("two forty five", "two four five"), ("three fifteen", "three one five"),
                            ("one oh five", "one zero five"), ("two ten", "two one zero"), ("ninety", "zero nine zero"), ("zero nine zero", "zero nine zero")):
            with self.subTest(said):
                self.assertEqual(line(f"Hey, the radio is in the forest, bearing {said}."), f"Radio in the forest, bearing {right}!")

    def test_distances_and_counts(self):
        for said, right in (("two fifty metres", "250 metres"), ("two hundred fifty metres", "250 metres"), ("fifteen hundred metres", "1500 metres"),
                            ("thirty five metres", "35 metres"), ("twenty two guys", "22 guys"), ("keypad two fifty metres", "keypad 2 50 metres")):
            self.assertEqual(clean(said), right)


class MapSquares(Case):
    def test_the_letter_or_its_word(self):
        self.check([("enemy tank on F6", "Contact! Tank, grid F6!"), ("enemy tank on foxtrot six", "Contact! Tank, grid Foxtrot 6!"),
                    ("enemy tank at grid f 6 keypad 2", "Contact! Tank, grid F6, keypad 2!")])

    def test_a_plain_letter_is_not_a_mistake(self):
        for said in ("enemy tank on F6", "I'm hit, I'm on F6 keypad two", "we need a logi in D7", "enemy hab on H4"):
            with self.subTest(said):
                s = suggest(said)
                right = [p.right for p in coach(said, closest(said, s.options), s.tip)[0] if p.kind == FIX]
                self.assertFalse([r for r in right if re.search(r"grid|[A-Z]\d", r)], right)


class VehicleNames(Case):
    def test_names_that_sound_alike(self):
        for heard, name in (("PMP", "BMP"), ("a PMP", "BMP"), ("APMP", "BMP"), ("a B.M.P.", "BMP"), ("ABMP2", "BMP-2"), ("a PTR", "BTR"), ("APTR", "BTR"), ("ABT are", "BTR"),
                            ("APT are", "BTR"), ("ABTR80", "BTR-80"), ("APRDM", "BRDM"), ("AMRAP", "MRAP"), ("AM Rap", "MRAP"), ("AIFV", "IFV"), ("AIFB", "IFV"),
                            ("AMBT", "tank"), ("AATGM", "ATGM"), ("AAPC", "APC"), ("a APC", "APC"), ("a hello", "helo"), ("AT-72", "T-72")):
            with self.subTest(heard):
                self.assertEqual(line(f"Guys, I see {heard} on the road around two hundred metres to the west."),
                                 f"Contact west! {name[0].upper() + name[1:]} on the road, two hundred metres!")

    def test_ordinary_words_are_not_vehicles(self):
        for said in ("hello guys how are you", "we meet at 3 p.m. but not today", "the apartments are nice", "let me wrap this up", "I have a map"):
            with self.subTest(said):
                self.assertNotRegex(clean(said), r"\b(?:bmp|btr|brdm|mrap|ifv|mbt|atgm|apc|helo)\b")


class EnemyBases(Case):
    def test_a_building_is_not_a_contact(self):
        self.check([
            ("Enemy hab somewhere", "Enemy HAB in the area, location unknown!"),
            ("Enemy fob nearby", "Enemy FOB close by!"),
            ("They have a fob 12 o'clock 200 meters", "Enemy FOB, at twelve o'clock, two hundred metres!"),
            ("There might be an enemy hab on the hill", "Possible enemy HAB on the hill!"),
            ("I found the enemy hab", "Eyes on an enemy HAB!"),
        ])

    def test_vague_places_are_kept(self):
        self.check([
            ("enemy tank somewhere", "Contact! Tank in the area, location unknown!"),
            ("there's a sniper around here", "Contact! Sniper close by!"),
            ("Enemies somewhere in the village", "Contact! Enemy in the village!"),
        ])
        for said in ("there's a hab somewhere around here", "there is a hab somewhere around here"):
            self.assertNotRegex(line(said) or "", r"nemy|\?")          # whose it is was not said, and it is no question
        self.assertEqual(line("is there a hab around here?"), "Is the spawn up?")


class LongMessages(Case):
    def test_calls_from_the_second_screenshots(self):
        self.check([
            ("Okay guys let's go to the bridge and watch our back", "Move to the bridge! Watch our six!"),
            ("Ah, guys two tanks and a bunch of infantry pushing from the southwest, like five hundred meters. They are heading to our ho to our hub.",
             "Contact south-west! Two tanks with multiple infantry, five hundred metres! Heading for our HAB!"),
            ("I'm bleeding, uh I'm behind the red house on F6 keypad too. Can a medic come? But careful, there is a sniper!",
             "I'm hit, need a medic! Behind the red house, grid F6, keypad 2! Careful, sniper!"),
            ("No no not the left one the betrayer on the right next to the bridge",
             "Negative, not the left one! BTR on the right, next to the bridge!"),
            ("Uh there was a tank here before but I don't see it anymore, maybe it went twist.",
             "Lost visual on the tank! Possibly moved west!"),
        ])

    def test_dots_show_what_is_missing(self):
        self.check([
            ("My mic was broken, enemy tank north", "... Contact north! Tank!"),
            ("Guys stop shooting, you are giving away our position", "Hold your fire! ..."),
            ("Two tanks from the north. They are heading to Zumari.", "Contact north! Two tanks! ..."),
            ("Two tanks from the north. They are heading to Arhab.", "Contact north! Two tanks! Heading for our HAB!"),
            ("Enemy tank north, my mic was broken, we need ammo", "Contact north! Tank! ... Need ammo!"),
        ])
        for said in ("Guys, there is a BTR, north-east, maybe 400 metres.", "Oh my god, I got killed", "Hey can someone please bring me some ammo?"):
            self.assertNotIn("...", line(said))

    def test_every_part_is_kept(self):
        self.check([
            ("There's a sniper on the roof, we need smoke to cross the road", "Contact! Sniper on the roof! Need smoke!"),
            ("Enemy tank coming from the north and we need anti tank right now", "Contact north! Tank! Need AT up here!"),
            ("I'm reloading, cover me", "Reloading! Cover me!"),
            ("There's no one here, let's move to the next flag", "No contact. Move to the next flag!"),
            ("Squad two, this is squad one, can you push the hill with us", "Squad 2, this is squad 1. Need you to push the hill with us, over."),
        ])

    def test_who_is_who(self):
        self.check([
            ("I'm down next to the truck, there's a machine gun in the window",
             "I'm hit, need a medic! Next to the truck! Enemy machine gun in the window!"),
            ("Enemy infantry near our tank on the left", "Contact left! Infantry!"),
            ("Two BTRs and a tank heading towards our fob", "Contact! Two BTRs and tank heading towards our FOB!"),
        ])
        for said in ("Our tank is heading to the flag", "our sniper is gone"):
            self.assertNotRegex(line(said) or "", "Contact|Lost")


class SquadWords(Case):
    def test_the_right_word_replaces_the_wrong_one(self):
        self.check([
            ("Enemy place on the hill.", "Enemy FOB on the hill!"), ("attack the enemy camp", "Attack the enemy FOB."),
            ("The place where the enemies spawn is behind that house", "Enemy HAB behind that house!"),
            ("Where is our spawn building?", "Where is our HAB?"), ("how many team points do we have", "How many tickets do we have?"),
            ("We need a supply truck at the hab", "Need a logi run at the HAB, over."),
            ("there is a truck with a machine gun on the road", "Contact! Technical on the road!"),
            ("our rocket guy is dead", "Our AT guy is dead."), ("i got killed by a rocket guy", "I got killed by an AT guy."), ("the enemy main base is there", "The enemy main is there."),
        ])
        for local in (False, True):
            self.assertIn("FOB = forward base", suggest("Enemy place on the hill.", local=local).tip)

    def test_ordinary_places_stay(self):
        for said in ("that's a nice place", "enemies in that place", "enemy place a mine on the road", "the doctor told me to rest", "enemy fob on the hill"):
            with self.subTest(said):
                s = suggest(said)
                self.assertNotIn("Squad word", s.tip if s else "")

    def test_every_word_has_a_meaning(self):
        for _, _, word in BETTER_WORDS:
            self.assertIn(word, ABOUT)
        for _, _, words in PLAIN:
            for word in [words] if words in ABOUT else words.split():
                self.assertIn(word, ABOUT)


class Explain(unittest.TestCase):
    def test_plain_english(self):
        for said, want in (
                ("Contact north, BTR, 300 metres.", "Enemy seen to the north, armoured troop carrier on wheels, 300 metres."),
                ("Squad 3, we need a logi run to the HAB at grid Delta 7 keypad 3, over.",
                 "Squad 3, we need a supply trip to the spawn bunker at map square D7, part 3."),
                ("Say again your last, over.", "Repeat that."), ("Watch your six.", "Look behind you."),
                ("Enemy FOB at D7 keypad 3", "Enemy forward base at map square D7, part 3"),
                ("Roger that, wilco.", "Understood, I'll do it."), ("5 mikes out", "5 minutes away"), ("Roger, out.", "Understood (end of talk)."),
                ("Break contact, regroup at the main road", "Stop fighting and get away, come back together at the main road"),
                ("We need AT on the point now!", "We need anti-tank on the point now!"),
                ("Suppress that window, we're flanking left.", "Keep shooting at that window, we're going around the left and hitting them from the side.")):
            with self.subTest(said):
                self.assertEqual(explain(said)[0], want)
        self.assertEqual(explain("The have his proxy, fall back to the rally.")[0],
                         "The spawn is blocked by enemies close to it, go back to the squad spawn point.")
        self.assertEqual(dict(explain("The HAB is proxied.")[1])["PROXIED"], ABOUT["PROXIED"])

    def test_ordinary_talk_is_not_changed(self):
        for said in ("The game is over.", "Come over here and help me build this.", "I have no idea what he said.", "Put your hat on.", "The radio is loud."):
            with self.subTest(said):
                self.assertEqual(explain(said), (said, []))

    def test_what_is_explained(self):
        class Fake:
            def text(self, audio):
                return audio if isinstance(audio, str) else ""
        hear = lambda game, mic: app.heard_text(game, mic, Fake())
        self.assertEqual(hear("contact north", None), "contact north")
        self.assertEqual(hear("we need a logi at the hab", "need logi at hab"), "we need a logi at the hab")     # speakers
        self.assertEqual(hear("get over here now", "what does proxied mean"), "what does proxied mean")          # repeated it
        s = settings.Settings(keys={"V": "LOCAL"})
        self.assertIn("Couldn't", app.meaning_card("", s)["line"])
        self.assertGreaterEqual(app.meaning_card("Wilco.", s)["seconds"], app.MEANING_SECONDS)


class LocalVoice(unittest.TestCase):
    RADIO_WORDS = r"(?i)\bover[.!]|\bover$|how copy|\bcopy\b|requesting|fire mission|affirm|wilco|roger|disregard|say again|sitrep|\bgrid\b|infantry!.*contact|^contact"

    def test_relaxed_wording(self):
        for said, want in (
                ("I think there is two hundred people on the right side of the river.", "Heads up, two hundred infantry on the right side of the river!"),
                ("Too many people coming from southeast, and there is a tank with them.", "Heads up, tank with a bunch of infantry to the south-east!"),
                ("There might be a tank to the south, not sure", "Might be a tank to the south!"),
                ("I got killed", "Damn, they got me!"), ("I'm hit", "I'm hit! Any medic around?"),
                ("Can you repeat that?", "Say that again?"), ("we need a logi in D7", "Any chance of a logi at D7?"),
                ("we should move to the ridge", "Let's move to the ridge!"), ("enemy tank is shooting our squad from the north", "Heads up, tank to the north! They're shooting our guys!")):
            with self.subTest(said):
                self.assertEqual(suggest(said, local=True).line, want)

    def test_no_radio_words_on_local(self):
        known = {options[0] for book in (REPLIES, URGENT, REQUESTS, QUESTIONS, SITUATIONS) for _, options, _ in book}
        self.assertEqual(set(LOCAL) - known, set())
        for book in (REPLIES, URGENT, REQUESTS, QUESTIONS, SITUATIONS):
            for _, options, _ in book:
                for option in LOCAL.get(options[0], options):
                    with self.subTest(option):
                        self.assertNotRegex(option, self.RADIO_WORDS)
        for said in ("enemy tank north 300 meters", "enemy hab on H4", "taking fire from the west", "we destroyed the tank", "we are pushing the hill"):
            for option in (suggest(said, local=True) or suggest("okay", local=True)).options:
                self.assertNotRegex(option, self.RADIO_WORDS)

    def test_radio_channels_stay_military(self):
        s = settings.Settings(keys={"V": "LOCAL", "B": "SQUAD", "G": "COMMAND"}, relaxed_local=True)
        self.assertIn(app.card("okay", "LOCAL", s)["line"], ("Got it.", "Yeah, got you."))
        for channel in ("SQUAD", "COMMAND"):
            self.assertIn(app.card("okay", channel, s)["line"], ("Roger.", "Roger that.", "Copy."))

    def test_local_is_military_unless_relaxed_is_on(self):
        s = settings.load()
        self.assertFalse(s.relaxed_local)
        for said in ("okay", "I got killed", "enemy tank coming from the north", "two guys behind the wall and I'm out of ammo", "can you repeat that?"):
            military = set(suggest(said).options)
            for _ in range(20):
                self.assertIn(app.card(said, "LOCAL", s)["line"], military)
            shown = app.prepared_card(said, s)
            self.assertFalse(shown["marks"])
            self.assertLessEqual(set(shown["line"].split("\n")), military)
            self.assertLessEqual(len(shown["line"].split("\n")), app.MOST_OPTIONS)

    def test_prepare_shows_both_ways(self):
        s = settings.Settings(keys={"V": "LOCAL", "B": "SQUAD", "G": "COMMAND"}, relaxed_local=True)
        shown = app.prepared_card("enemy tank coming from the north", s)
        self.assertEqual([keys for keys, _ in shown["marks"]], ["B/G", "V"])
        self.assertEqual(len(shown["line"].split("\n")), 2)
        self.assertIn("Heads up", shown["line"].split("\n")[1])


class Tighten(Case):
    def test_small_talk_is_left_alone(self):
        for said in ("Man it's like really hot today", "Yeah. Do you really like cars?", "Thanks man, appreciate it", "Hi everyone how are you doing today",
                     "that gun is mine", "I was dead tired yesterday"):
            with self.subTest(said):
                self.assertIsNone(suggest(said))

    def test_tighten(self):
        self.assertEqual(line("Okay so guys I think we should move to the north ridge"), "Move to the north ridge!")

    def test_keeps_negation(self):
        self.assertIn("Don't", line("Guys please just don't shoot the truck"))


class Wording(unittest.TestCase):
    def test_every_option_reads_like_a_sentence(self):
        for said in ("enemy tank north 300 meters", "I got shot", "we need some ammo at the hab", "two guys on the roof", "too many people from 230"):
            for option in suggest(said).options:
                with self.subTest(option):
                    self.assertRegex(option, r"^[A-Z0-9].*[.!?]$")
                    self.assertNotRegex(option, r"  | ,|[{}]|!!")

    def test_player_hears_more_than_one_way(self):
        self.assertGreater(len({review("enemy tank coming from the north")[1].line for _ in range(60)}), 1)


class Coach(unittest.TestCase):
    def marks(self, said):
        s = suggest(said)
        line = closest(said, s.options)
        pieces, spots, tip = coach(said, line, s.tip)
        return pieces, spots, tip, line

    def test_each_wrong_word_gets_the_right_one(self):
        for said, want in (
                ("I think there's 200 people on the right side of the river.", {"people": "infantry"}),
                ("There is an enemy place on the hill", {"place": "FOB"}),
                ("we need a supply truck at the hab", {"supply truck": "logi"}),
                ("Okay guys let's go to the bridge and watch our back", {"let's go": "Move", "back": "six"}),
                ("I'm bleeding, I'm behind the red house on F6 keypad two.", {"bleeding": "hit"}),
                ("Uh there was a tank here before but I don't see it anymore, maybe it went west.",
                 {"don't see it anymore": "Lost visual", "maybe it went": "Possibly moved"}),
                ("How many team points do we have", {"team points": "tickets"}),
                ("Okay", {"Okay": "Roger"}), ("I got killed", {"I got killed": "I'm down"})):
            with self.subTest(said):
                pieces = self.marks(said)[0]
                got = {p.text.strip(" ,.!?"): p.right for p in pieces if p.kind == FIX and p.text != "+"}
                self.assertLessEqual(want.items(), got.items())

    def test_fillers_go_and_missing_facts_are_asked_for(self):
        pieces, _, tip, _ = self.marks("Uh I got killed by a tank")
        self.assertIn(("Uh", SKIP), [(p.text, p.kind) for p in pieces])
        self.assertIn(("which way?", ASK), [(p.right, p.kind) for p in pieces])
        self.assertEqual(tip, "")

    def test_bearings(self):
        pieces, _, _, said = self.marks("Contact BMP It's here three hundred degrees")
        self.assertEqual(said, "Contact, bearing three zero zero! BMP!")
        self.assertIn(("300 degrees", "bearing three zero zero"), [(p.text, p.right) for p in pieces])
        self.assertIn(("it's here", SKIP), [(p.text, p.kind) for p in pieces])
        self.assertNotIn("two four zero", [p.right for p in self.marks("Enemy tank on the left, bearing 240")[0]])       # may have been said right

    def test_only_a_proper_contact_is_good(self):
        for said in ("Contact north! Tank, three hundred metres!", "Contact, bearing three zero zero! BMP, two hundred metres!", "Contact infantry, grid Hotel 4!", "Contact infantry on H4",
                     "Contact tank north", "Taking fire from the left! Enemy tank!", "Eyes on a tank to the north, over."):
            with self.subTest(said):
                self.assertEqual(review(said), ("good", None))
        for said in ("Contact there is a tank on the left I think", "Contact guys two people on the right", "Contact 240 degrees tank",
                     "Taking fire north a helicopter"):
            with self.subTest(said):
                self.assertEqual(review(said)[0], "say")

    def test_not_an_enemy_and_not_us(self):
        self.assertIn("Friendlies under fire", line("Contact north! Tank! Our guys are there, they're shooting our guys!"))
        self.assertNotIn("Taking fire", line("Enemy tank to the north! Friendlies under fire!") or "")
        self.assertNotIn("Contact", line("Break contact, regroup at the main road") or "")

    def test_right_words_are_left_alone(self):
        for said in ("I'm reloading, cover me", "Bro what are you doing, get on the flag", "Two BTRs and a tank heading towards our fob",
                     "Not that house, the house on the left", "I'm down next to the truck, there's a machine gun in the window"):
            with self.subTest(said):
                self.assertEqual([p for p in self.marks(said)[0] if p.kind == FIX], [])

    def test_nothing_is_lost_or_made_up(self):
        for said in ("Ah, guys two tanks and a bunch of infantry pushing from the southwest, like five hundred meters. They are heading to our hub.",
                     "No no not the left one the betrayer on the right next to the bridge", "somebody is shooting at us from the left",
                     "Enemy tank north, my mic was broken, we need ammo, I'm hit! Any medic around?",
                     "too many people coming from the southeast with a tank", "The enemy captured the flag", "stop shooting it's friendly"):
            with self.subTest(said):
                pieces, spots, _, line = self.marks(said)
                self.assertEqual(re.sub(r"\bone\b", "1", _bare(" ".join(p.text for p in pieces))), _bare(clean(said)))     # the whole sentence, in order
                self.assertEqual(sorted(p.right for p in pieces if p.kind == FIX), sorted(line[a:b] for a, b in spots))


class Rewards(unittest.TestCase):
    WRONG, RIGHT = "Too many people coming from the north", "Contact north! Multiple infantry!"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "progress.json"
        quiet = mock.patch("progress.log")                           # tests must not write in the real log
        quiet.start()
        self.addCleanup(quiet.stop)
        self.s = settings.Settings(keys={"V": "LOCAL", "B": "SQUAD"})
        self.progress = Progress(self.path)

    def say(self, said, **kw):
        return app.card(said, "SQUAD", kw.get("s", self.s), self.progress)

    def test_wrong_right_wrong_right(self):
        self.assertNotIn("Fixed", self.say(self.WRONG)["tip"])
        self.assertIn("infantry", self.say(self.RIGHT)["line"])
        self.assertIsNone(self.say(self.RIGHT))                       # only once
        again = self.say(self.WRONG)
        self.assertIn("Slipped again", again["tip"])
        self.assertNotIn("Slipped again", self.say(self.WRONG)["tip"])
        self.assertTrue(self.say(self.RIGHT)["won"])
        self.assertIsNone(self.say(self.RIGHT))
        lesson = self.progress.lessons["people"]
        self.assertEqual((lesson["right"], lesson["times"], lesson["rewards"]), ("infantry", 3, 2))

    def test_another_wrong_word_for_the_same_thing_is_a_slip_too(self):
        self.say(self.WRONG)
        self.say(self.RIGHT)
        self.assertIn("“guys” should be “infantry”", self.say("Contact north! Two guys!")["tip"])
        self.assertNotIn("Slipped", self.say("Contact north! Two guys!")["tip"])

    def test_every_right_way_counts_whichever_was_shown(self):
        for right in ("Roger.", "Roger that."):
            for _ in range(8):                                        # the suggestion is picked at random
                self.progress = Progress(self.path.with_name("none.json"))
                self.progress.lessons = {}
                self.say("okay got it")
                self.assertTrue(self.say(right)["won"])
                self.assertIn("Slipped again", self.say("okay got it")["tip"])

    def test_never_wrong_is_never_rewarded(self):
        self.assertIsNone(self.say(self.RIGHT))

    def test_remembered_after_a_restart(self):
        self.say(self.WRONG)
        self.progress = Progress(self.path)
        self.assertTrue(self.say(self.RIGHT)["won"])
        self.progress = Progress(self.path)
        self.assertIsNone(self.say(self.RIGHT))
        self.assertIn("Slipped again", self.say(self.WRONG)["tip"])

    def test_one_fixed_and_another_wrong_in_the_same_call(self):
        self.say("Contact north! Two people!")
        tip = self.say("there is a helicopter and infantry to the north")["tip"]
        self.assertIn("Fixed: “infantry”", tip)
        self.assertFalse(self.progress.lessons["helicopter"]["fixed"])

    def test_any_place_is_the_same_lesson(self):
        self.assertEqual({lesson_key(r) for r in ("grid Hotel 4", "grid Delta 7, keypad 3", "Hotel 4")}, {"grid"})
        self.assertEqual({lesson_key(r) for r in ("bearing three zero zero", "bearing two four zero")}, {"bearing"})
        self.say("enemy tank on H4")
        self.assertNotIn("grid", self.progress.lessons)               # "H4" is fine, so there is nothing to learn

    def test_the_opposite_is_not_right(self):
        self.progress.lessons = {"there's": dict(said="there's", right="Contact", key="contact", ways=["contact"], times=1, fixed=False, rewards=0)}
        for said in ("No contact", "Break contact", "Lost contact"):
            self.say(said)
            self.assertFalse(self.progress.lessons["there's"]["fixed"], said)

    def test_the_reward_names_the_words_that_were_used(self):
        self.progress.lessons = {"there's": dict(said="there's", right="Contact", key="contact", ways=["contact"], times=1, fixed=False, rewards=0)}
        self.assertIn("eyes on", self.say("Eyes on a tank to the north, over.")["line"])

    def test_a_question_mark_from_the_microphone_does_not_hide_a_report(self):
        self.say("Two trucks full of enemies coming from the south")
        shown = self.say("Too many people pushing from the south?")
        self.assertIn("Fixed: “pushing”", shown["tip"])
        self.assertIn("infantry", shown["line"])
        for said in ("Are they pushing from the south?", "You guys pushing from the south?", "Is there a tank to the north?", "We pushing the south?"):
            self.assertEqual(review(said), ("unclear", None), said)

    def test_a_report_without_a_suggestion_still_counts(self):
        for said in ("They're pushing us", "They're pushing us?"):
            self.progress.lessons = {}
            self.say("Two trucks full of enemies coming from the south")
            self.assertTrue(self.say(said)["won"], said)

    def test_chatter_is_not_rewarded(self):
        self.say(self.WRONG)
        self.assertIsNone(self.say("I love playing infantry in this game"))

    def test_works_with_your_own_words_hidden(self):
        s = settings.Settings(keys={"B": "SQUAD"}, show_what_you_said=False)
        self.say(self.WRONG, s=s)
        self.assertTrue(self.say(self.RIGHT, s=s)["won"])

    def test_preparing_does_not_count(self):
        app.prepared_card(self.WRONG, self.s)
        self.assertEqual(self.progress.lessons, {})

    def test_a_damaged_file_starts_fresh(self):
        for text in ("{oops", "[]", '{"infantry": 3}', '{"infantry": {"right": "infantry"}}'):
            self.path.write_text(text, encoding="utf-8")
            self.assertEqual(Progress(self.path).lessons, {})


class OneGlance(unittest.TestCase):
    """The subtitle shows one sentence, and only the few marks that matter."""
    LONG = "I'm getting shot too many people from 230 and an enemy place on the hill and we need ammo, I'm hit! Any medic around?"

    def test_only_a_few_marks(self):
        shown = app.card(self.LONG, "SQUAD", settings.Settings(keys={"B": "SQUAD"}))
        self.assertEqual(len(shown["notes"]), MOST_FIXES)
        self.assertIn("place", [wrong for *_, wrong in shown["notes"]])          # the Squad word goes first
        self.assertNotIn("pieces", shown)

    def test_the_wrong_word_is_above_the_right_one(self):
        shown = app.card("Two people on the left, 200 meters", "SQUAD", settings.Settings(keys={"B": "SQUAD"}))
        (start, end, wrong), = shown["notes"]
        self.assertEqual((shown["line"][start:end], wrong), ("infantry", "people"))

    def test_one_question_at_most(self):
        shown = app.card("Enemy tank", "SQUAD", settings.Settings(keys={"B": "SQUAD"}))
        self.assertEqual((shown["ask"], shown["tip"]), ("which way?", ""))

    def test_a_word_is_explained_once(self):
        s, taught = settings.Settings(keys={"B": "SQUAD"}), set()
        self.assertIn("FOB =", app.card("There is an enemy place on the hill", "SQUAD", s, taught=taught)["tip"])
        self.assertEqual(app.card("There is an enemy place on the hill", "SQUAD", s, taught=taught)["tip"], "")

    def test_every_kind_of_card_can_be_drawn(self):
        s = settings.Settings(keys={"B": "SQUAD"})
        for shown in (app.card(self.LONG, "SQUAD", s), app.card("Enemy tank " + "in the village " * 12, "SQUAD", s), app.prepared_card(self.LONG, s), app.prepared_card("", s), app.meaning_card(self.LONG, s)):
            for screen in ((3440, 1440), (1920, 1080), (1280, 720)):
                picture = render(screen=screen, **{k: v for k, v in shown.items() if k != "seconds"}).picture
                self.assertLess(picture.width, screen[0] * 0.65)


class TimeOnScreen(unittest.TestCase):
    def test_longer_text_stays_longer(self):
        s = settings.Settings(keys={"V": "LOCAL"})
        seconds = [app.card(said, "LOCAL", s)["seconds"] for said in (
            "okay", "Enemy tank coming from the north.", "A fighter jet is killing our friends at 300 metres on H4.")]
        self.assertEqual(seconds, sorted(set(seconds)))
        self.assertLess(seconds[0], s.seconds_on_screen + 1)
        self.assertEqual(app.reading_time(s, "word " * 500), app.LONGEST)
        self.assertGreaterEqual(app.prepared_card("okay", s)["seconds"], app.PREPARE_SECONDS)


if __name__ == "__main__":
    unittest.main()
