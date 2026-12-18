"""The phrase book: what players say -> how a soldier would say it.

Each entry is (pattern, [ways to say it], tip). Add your own freely.
These are for the radio (squad and command); local.py has the relaxed versions for local voice.
{at} becomes the place that was mentioned, for example " at the HAB", or nothing.
{dir} is the direction, for example " west".
"""

# The whole call must match one of these (fillers and punctuation already removed).
REPLIES = [
    (r"(?:.* )?over and out", ["Out."], '"Over" = your turn. "Out" = I\'m done. Never both.'),
    (r"(?:sorry )?(?:what|what was that|what did (?:you|he|they) say|come again|huh|pardon|"
     r"(?:can|could) you (?:repeat|say)(?: that| it)?(?: again)?|repeat(?: that| it)?(?: again)?|say (?:that|it) again|"
     r"i (?:didn t|did not|couldn t|can t) (?:hear|catch|get|understand)(?: (?:that|you|it|him|what you said))?)(?: sorry)?",
     ["Say again, over.", "Say again your last.", "Didn't copy, say again."], ""),
    (r"(?:can|do) (?:you|anyone|anybody|everyone|you all) hear me(?: now)?|(?:mic|mike|radio) (?:check|test)|"
     r"is my (?:mic|mike) (?:working|on|ok|okay)|testing(?: testing)?(?: (?:1 2 3|123|1 2|12))?",
     ["Radio check, over.", "Radio check, how copy?"], ""),
    (r"(?:yes |yeah )?(?:i|we) (?:can )?hear you(?: (?:fine|good|well|clearly|loud and clear))?",
     ["Loud and clear.", "Got you loud and clear."], ""),
    (r"roger wilco|(?:i ll|we ll|i will|we will|will) (?:do|do it|do that|get it done)|(?:i m|we re) on it|on it",
     ["Wilco.", "Roger, on it."], '"Wilco" = got it and doing it.'),
    (r"got it|gotcha|got you|understood|i (?:understand|hear you|heard you)|10 4|104|"
     r"all ?right(?: then)?|ok|okay|ok cool|okay cool|sounds good",
     ["Roger.", "Roger that.", "Copy."], ""),
    (r"(?:wait|hold on|hang on|hold up|1 second|1 sec|(?:wait|hold on|hang on|give me|gimme) (?:a|1) (?:sec|second|minute|moment))",
     ["Wait one.", "Stand by."], ""),
    (r"never ?mind(?: that)?|(?:ignore|forget|scratch) (?:that|it|what i said|my last)",
     ["Disregard my last.", "Scratch that, disregard."], ""),
    (r"yes|yeah|yep|yup|yes sir|correct|that s right|that is right", ["Affirmative.", "Affirm."], ""),
    (r"no|nope|nah|no sir|that s wrong|that is wrong", ["Negative."], ""),
    (r"i (?:don t|do not) know|no idea|i have no idea|not sure", ["Unknown.", "No idea, wait one."], ""),
    (r"i (?:can t|cannot|can not)(?: do (?:it|that))?|i m busy", ["Unable.", "Negative, can't do it right now."], ""),
]

# Correct as they are.
GOOD = {
    "roger", "roger that", "wilco", "say again", "say again over", "say again your last", "out", "over", "affirmative",
    "affirm", "negative", "wait one", "wait out", "stand by", "disregard", "disregard my last", "radio check",
    "radio check over", "loud and clear", "lima charlie", "copy", "copy that", "roger out", "wilco out", "roger over",
    "standing by", "contact", "unknown", "unable", "on me", "clear", "all clear", "reloading", "covering", "set",
    "in position", "frag out", "smoke out", "cease fire", "hold fire", "moving", "oscar mike",
}

# Danger right now: checked before enemy reports.
URGENT = [
    (r"^(?:(?:enemy |watch out )?(?:rpg|rockets?)\W*)+$", ["RPG! Get down!", "Rocket! Take cover!"], ""),
    (r"\b(?:stop shooting (?:me|us|at (?:me|us))|(?:you|you're|you are|who is|who's) (?:shooting|shot|killing|killed) "
     r"(?:at )?(?:me|us|your own|a friendly|friendlies|(?:our|your) (?:own )?(?:guys|friends|team|teammates?|squad|people))|team ?kill(?:ing|er|ed)?|friendly fire|i'm (?:a )?friendly|we're friendl(?:y|ies))\b",
     ["Cease fire! Cease fire! Friendlies!", "Check fire! Friendlies!"], ""),
    (r"\b(?:that's|he's|they're|those are) (?:a )?(?:friendly|friendlies|ours|one of ours)\b(?! [a-z])",
     ["Friendly! Friendly!", "Check fire, that's a friendly!"], ""),
    (r"\b(?:don't shoot|do not shoot|stop shooting|stop firing|don't fire|hold your fire|nobody shoot)\b(?! (?:the|that|those|at)\b)",
     ["Hold your fire!", "Cease fire! Cease fire!"], ""),
    (r"\b(?:enemy (?:grenade|frag)|(?:there's|there is) a grenade|grenade[, ]+grenade)|^grenade\W*$",
     ["Grenade! Get down!", "Grenade! Move!"], ""),
    (r"\b(?:throwing|i threw|gonna throw)\b.*\b(?:grenade|frag|nade)\b", ["Frag out!"], ""),
    (r"\b(?:throwing|i threw|popping|gonna throw|i popped)\b.*\bsmoke\b", ["Smoke out!", "Popping smoke!"], ""),
    (r"\b(?:incoming|(?:mortars?|artillery|arty|rockets?|shells?) (?:is |are )?(?:incoming|coming|landing|falling|hitting|on us|on top of us)|"
     r"(?:we're|we are|i'm) (?:getting|being) (?:mortared|shelled|bombed|hit by mortars?))\b",
     ["Incoming! Take cover!", "Incoming! Get down!"], ""),
]

# "need to kill the mortars" and "get out of the smoke" are not requests for mortars or smoke.
NEED = (r"(?:(?:need|needs|want|require)(?! to\b)|requesting|request|send|bring|give|"
        r"get(?! (?:out|in|into|down|away|off|up|on|to|back|killed|shot)\b)|"
        r"(?:can|could) (?:i|we|someone|anyone|somebody|you) (?:have|use)|anyone (?:has|have|got))")

# Requests: skipped when the speaker says they do NOT need it, or is offering to do it.
REQUESTS = [
    (r"\bhelp (?:me |us )?(?:to )?(?:build|dig|shovel)\b|\bneed (?:\w+ )?(?:builders|shovels|people to build)\b", ["Shovels out! Get this built!", "Need shovels{at}!"], ""),
    (r"\b(?:can|could) (?:someone|anyone|somebody|you) drive\b|\bwho can drive\b|\bneed a driver\b", ["Need a driver!", "Who's driving?"], ""),
    (r"\blow on (?:health|hp|blood)\b|\b(?:almost|nearly) dead\b", ["I'm hurt! Need a medic{at}!", "I'm in bad shape, need a medic{at}!"], ""),
    (rf"\b{NEED}\b.*\b(?:medic|revive|heal(?:ing)?|bandage)\b|\b(?:revive|heal) me\b|\b(?:can|could) (?:a|the|any|our) medic\b|\bwhere(?:'s| is) (?:the |our |a )?medic\b|^medic\W*(?:medic\W*)*$",
     ["Medic! Need a medic{at}!", "Medic up{at}!"], ""),
    (r"\b(?:out of|no more|ran out of) (?:ammo|bullets|mags|rockets)\b|^no (?:ammo|bullets)\b",
     ["I'm out! Need ammo{at}!", "Out of ammo, need a resupply{at}!"], ""),
    (rf"\b{NEED}\b.*\bammo(?: bag)?\b|\blow on (?:ammo|bullets|mags)\b", ["Need ammo{at}!", "Running low, need a resupply{at}."], ""),
    (rf"\b{NEED}\b.*\b(?:build|builds|construction) (?:supplies|points)\b", ["Need build supplies{at}, over."], ""),
    (rf"\b{NEED}\b.*\b(?:mortars?|artillery|arty|fire support)\b",
     ["Fire mission{at}, over.", "Need mortars{at}, over."], ""),
    (rf"\b{NEED}\b.*\b(?:logi|logistics|supplies|supply)\b", ["Need a logi run{at}, over.", "Requesting supplies{at}, over."], ""),
    (rf"\b{NEED}\b.*\bsmoke\b", ["Need smoke{at}!", "Get some smoke down{at}!"], ""),
    (rf"\b{NEED}\b.*\b(?:anti[- ]?tank|lat|hat|rocket|rpg|launcher)\b|\bneed (?:an? )?at\W*$", ["Need AT up here{at}!", "Get me an AT{at}!"], ""),
    (rf"\b{NEED}\b.*\b(?:transport|ride|pick ?up|lift|evac|extract(?:ion)?)\b|\bpick (?:me|us) up\b",
     ["Need a pickup{at}, over.", "Requesting transport{at}, over."], ""),
    (rf"\b{NEED}\b.*\b(?:air support|cas|airstrike|air strike)\b", ["Requesting air support{at}, over."], ""),
    (rf"\b{NEED}\b.*\b(?:backup|back up|help|support|reinforcements?|more people|more guys)\b|^(?:please )?help(?: (?:me|us))?\b|\bhelp (?:me|us)\b",
     ["Need support{at}!", "We need support{at}, now!"], ""),
    (r"\b(?:cover (?:me|us)|(?:need|give me|give us) (?:some )?(?:cover(?:ing fire)?|suppress(?:ion|ing fire)))\b",
     ["Cover me, moving!", "Cover me!"], ""),
]

# Asked as questions.
QUESTIONS = [
    (r"\b(?:is|are) (?:anyone|anybody|any of you|you guys|everyone) (?:still )?(?:alive|up|ok|okay|there)\b|\bwho(?:'s| is) (?:still )?alive\b", ["Who's still up?", "Sound off!"], ""),
    (r"\bwhat(?:'s| is) (?:happening|going on|the situation)\b", ["What's the situation?", "Sitrep, over."], ""),
    (r"\bwho(?:'s| is)? (?:shot|killed|killing|shooting|hit|got) (?:at )?(?:me|us|our \w+)\b|\bwhere(?:'s| is| are| did) .*\b(?:com(?:e|ing) from|shooting from)\b", ["Where's that fire coming from?", "Anyone got eyes on that shooter?"], ""),
    (r"\b(?:i'm|we're) lost\b|\bwhere am i\b", ["I've lost you, mark your position.", "Need a mark, I'm off track."], ""),
    (r"\bwhere (?:are|is) (?:you|everyone|everybody|the squad|my squad|our squad)\b", ["What's your position?", "Mark your position, over."], ""),
    (r"\bwhere(?:'s| is) (?:the |their )?(?:enemy )?hab\b(?<=enemy hab)", ["Anyone got eyes on the enemy HAB?"], ""),
    (r"\bwhere(?:'s| is) (?:the |their )?(?:enemy )?fob\b(?<=enemy fob)", ["Anyone got eyes on the enemy FOB?"], ""),
    (r"\bwhere(?:'s| is) (?:the |their )?(?:enemy )?radio\b(?<=enemy radio)", ["Anyone got eyes on the enemy radio?"], ""),
    (r"\bwhere(?: are|'s| is|'re) (?:the )?(?:enem(?:y|ies)|they|he|it|shots?|fire|that|this)\b|\b(?:can|does) (?:anyone|anybody|you) see\b",
     ["Anyone got eyes on?", "Where's it coming from?"], ""),
    (r"\bwhat (?:do|should|are) (?:we|i) (?:do|doing)\b|\bwhere (?:do|should) (?:we|i) go\b|\bwhat(?:'s| is) the plan\b", ["What's the plan, boss?", "What's our objective?"], ""),
    (r"\b(?:who is|who's) (?:the )?(?:squad leader|leader|sl)\b", ["Who's leading this squad?"], ""),
    (r"\bwhere(?:'s| is) (?:the |our )?(?:hab|spawn|fob|rally)\b|(?<!there )(?<!it )(?<!that )(?<!this )(?<!here )(?<!they )\b(?:is there|is|do we have) (?:the |our |a |an )?(?:hab|spawn|rally)\b",
     ["Is the spawn up?", "Where's our spawn, over?", "Where is our HAB?"], ""),
]

NOT_SPECIFIC = r"(?! (?:tanks?|vehicles?|btrs?|bmps?|trucks?|heli|helicopters?|snipers?|armou?r|infantry|hab|fob|radio)\b)"

# Everything else. Skipped for questions, and for "not ..." unless the pattern itself says so.
SITUATIONS = [
    (r"\b(?:watch|cover|check|look)(?: to)?(?: the| our| your)? left(?: side| flank)?\b", ["Eyes left!", "Watch that left flank!"], ""),
    (r"\b(?:watch|cover|check|look)(?: to)?(?: the| our| your)? right(?: side| flank)?\b", ["Eyes right!", "Watch that right flank!"], ""),
    (r"\b(?:watch|cover|check|look) (?:our|the|my|your) (?:backs?|rear|6)\b|\blook behind\b", ["Watch our six!", "Eyes on the rear!"], ""),
    (r"\bflank (?:\w+ )?(?:from |to |on )?(?:the |our |their )?left\b", ["Flank left!", "Hook left, hit them from the side!"], ""),
    (r"\bflank (?:\w+ )?(?:from |to |on )?(?:the |our |their )?right\b", ["Flank right!", "Hook right, hit them from the side!"], ""),
    (r"^(?:check|clear|search) (?:the|that|this) (?:building|house|room|compound)\W*$", ["Clear that building!", "Stack up, we're clearing it!"], ""),
    (r"^(?:stop\W*)+$|\b(?:don't|nobody|do not) move\b|\bstay still\b", ["Hold!", "Freeze! Hold position!"], ""),
    (r"\bstop the (?:car|truck|vehicle|tank|btr|logi)\b", ["Driver, stop!", "Halt! Halt!"], ""),
    (r"^turn (?:to the )?left\W*$", ["Driver, left!", "Come left!"], ""),
    (r"^turn (?:to the )?right\W*$", ["Driver, right!", "Come right!"], ""),
    (r"\bturn (?:it |us |the \w+ )?around\b", ["Turn us around!", "Driver, turn around!"], ""),
    (r"\b(?:stay|get|keep) low\b|\bheads? down\b", ["Stay low!", "Heads down!"], ""),
    (r"^(?:be |everyone be |guys be )?careful\W*$|^watch out\W*$", ["Stay sharp.", "Eyes open."], ""),
    (r"\b(?:don't|do not) go (?:to the )?left\b", ["Stay off the left!", "Negative, don't go left!"], ""),
    (r"\b(?:don't|do not) go (?:to the )?right\b", ["Stay off the right!", "Negative, don't go right!"], ""),
    (r"\b(?:don't|do not) go (?:there|in|that way|in there)\b", ["Stay out of there!", "Negative, stay clear of there!"], ""),
    (r"^(?:(?:good|great|nice) (?:job|work)|well done)(?: (?:guys|man|bro|team|everyone|squad))?\W*$", ["Good work.", "Good job.", "Solid work, squad."], ""),
    (r"^(?:nice|good|great) (?:shot|kill|hit)(?: (?:guys|man|bro|dude))?\W*$", ["Good hit!", "Good effect on target."], ""),
    (r"^i missed(?: (?:him|it|them))?\W*$", ["Missed! Adjusting!", "No hit!"], ""),
    (r"\bi hit (?:him|them|1)\b", ["He's hit!", "Good hit on him!"], ""),
    (r"\b(?:they|enem(?:y|ies)) (?:are |is )?(?:dropping|throwing|popping|using) smoke\b|\bthey're (?:dropping|throwing|popping|using) smoke\b|^enemy smoke\b", ["Enemy smoke{dir}!", "They're popping smoke{dir}! Watch it!"], ""),
    (r"\b(?:they(?:'re| are)|enem(?:y|ies)(?: is| are)?) building (?:a |the )?(?:hab|fob|radio|spawn)\b", ["Enemy FOB going up{dir}!", "They're setting up a FOB{dir}!"], ""),
    (r"\b(?:dig|dig up|destroy|shovel) (?:the|their|that|this|down the) radio\b", ["Dig that radio!", "Get shovels on that radio!"], ""),
    (r"^(?:please )?(?:build|finish|get) (?:the|that|this|a) (?:hab|fob|spawn)(?: up)?\W*$", ["Get that HAB up!", "Shovels on the HAB!"], ""),
    (r"\b(?:have no|no more|there's no|there is no|don't have (?:a|any)) (?:spawns?|habs?|rally)\b|^no spawns?\W*$", ["No spawn! Get a HAB up!", "We've got no spawn, need one now!"], ""),
    (r"\b(?:i'm|i am) (?:all )?(?:alone|by myself|the only one|on my own)\b", ["I'm on my own{at}! Need support!", "By myself here{at}, need help!"], ""),
    (r"\boutnumbered\b|\btoo many of them\b", ["We're outnumbered{at}! Need support!", "Too many of them{dir}! Need guns here!"], ""),
    (r"\b(?:they're|they are|enem(?:y|ies)(?: is| are)?) (?:everywhere|all around(?: us)?|all over(?: the place| us)?|on all sides)\b", ["Contact, all sides!", "They're all around us!"], ""),
    (r"\b(?:we're|we are) (?:getting|being) (?:destroyed|wiped|overrun|killed|smashed|pushed)\b|\b(?:we're|we are) (?:losing|dying)(?: this| the (?:game|fight)| badly)?\W*$", ["We're taking heavy losses!", "We're losing ground! Need support!"], ""),
    (r"\b(?:i'm|i am) (?:the |a |your )?medic\b", ["Medic here.", "I'm your medic, call if you're hit."], ""),
    (r"\b(?:killed (?:our|the|my) medic|medic(?:'s| is| got) (?:dead|down|killed))\b", ["Medic's down!", "We've lost the medic!"], ""),
    (r"\b(?:don't|do not) give up\b|\b(?:i'm |i am )?(?:coming|going) to (?:revive|heal|get|help|save) you\b", ["Hang on! I'm coming to you!", "Stay with me, I'm on my way!"], ""),
    (r"^(?:just )?give up\b", ["Give up and come back in.", "Spawn back in."], ""),
    (r"\b(?:respawning|respawned|(?:i'm|i am) (?:spawning|back))\b", ["Coming back in.", "I'm back in."], ""),
    (r"\b(?:i'm|i am|we're|we are) going in\b", ["Going in! Cover me!", "Entering now!"], ""),
    (r"^(?:i'm|i am|we're|we are) (?:moving|going)(?: now)?\W*$", ["Moving!", "Moving, cover me!"], ""),
    (r"^(?:i'm|i am|we're|we are) (?:on|at|in) (?:the |our )?(?:flag|point|objective|cap)\W*$", ["On the objective.", "On the point, holding."], ""),
    (r"\b(?:can't|cannot|don't) see\b.*\bsmoke\b|\btoo much smoke\b", ["I'm blind, too much smoke!", "No visual, smoke's in the way."], ""),
    (r"^i (?:can't|cannot) see\W*$", ["No visual.", "I've got no eyes on."], ""),
    (r"\btoo (?:loud|much noise|noisy)\b", ["Too much noise, say again.", "Say again, can't hear over the noise."], ""),
    (r"\b(?:i |we )?hear (?:footsteps|steps|someone|somebody|something|movement|them|voices)\b", ["I hear movement{dir}!", "Movement, close{at}!"], ""),
    (r"\b(?:he|they)(?:'s|'re| is| are) (?:\w+ )?(?:close|near|next to us)\b", ["He's close! Watch it!", "Enemy close! Eyes open!"], "Say which way."),
    (r"\b(?:pinned(?: down)?|(?:can't|cannot) (?:move|get out|peek)|suppressed|(?:i'm|we're) stuck)\b",
     ["I'm pinned down{at}! Need smoke!", "Pinned{at}! Get some fire on them!"], ""),
    (r"\b(?:i'm|i am|we're|we are) (?:surrounded|trapped|cut off)\b", ["We're cut off{at}! Need help!", "They're all around us{at}!"], ""),
    (r"\breload(?:ing)?\b", ["Reloading! Cover me!", "Changing mags!"], ""),
    (r"\b(?:i'm|i am) (?:bandaging|healing)\b", ["Patching up, cover me!", "Bandaging, wait one."], ""),
    (r"\b(?:hab|fob|radio|spawn|rally)(?:'s| is| got| was| has been) (?:down|gone|dead|destroyed|lost|burned|overrun)\b|"
     r"\b(?:hab|fob|radio|spawn|rally) (?:destroyed|overrun)\b|^(?:the |our )?(?:hab|fob|radio|spawn|rally) (?:down|gone)\W*$|"
     r"\b(?:lost|losing) (?:the |our )?(?:hab|fob|radio|spawn|rally)\b",
     ["We've lost the spawn! Get a new one up!", "Spawn is down, need another one now.", "HAB is down, need another one now."], ""),
    (r"\b(?:hab|spawn|rally)(?:'s| is) (?:\w+ )?(?:blocked|proxied|proxy|camped|under attack)\b|\b(?:camping|blocking|at|on) (?:the |our )(?:spawn|hab) \W*$",
     ["Spawn is hot! Clear it out!", "They're on our spawn! Need guns there!", "HAB is proxied!"], ""),
    (r"\b(?:hab|spawn|rally)(?:'s| is) (?:up|ready|done|built|placed|available)\b", ["Spawn is up, come in on it.", "HAB is up, spawn on it.", "Spawn's good, get up here."], ""),
    (r"\b(?:enem(?:y|ies)|they)(?:'ve| have| just)? (?:captured|took|capped|got|stole) (?:the |our |this )?(?:flag|point)\b", ["We lost the flag!", "Flag's gone, we need it back!"], ""),
    (r"\b(?:losing|lost) (?:the |this |our )?(?:flag|point|objective|cap)\b", ["We're losing the point! Get on it!", "Need bodies on the flag, now!"], ""),
    (r"\b(?:captured|capped|took|taken|got|secured) (?:the |this )?(?:flag|point|objective|cap)\b", ["Objective secured.", "Flag's ours. Set up defence."], ""),
    (r"\b(?:get|go|stay|everyone|everybody|jump) (?:in|on|to|inside) (?:the |this )?(?:flag|point|objective|cap)\b", ["Get on the flag!", "Bodies on the flag, let's go!"], ""),
    (r"\b(?:fall|pull) back\b|\b(?:go|get|run) back\b(?! (?:to|on|in|up)\b)|\bretreat\b|\brun away\b", ["Fall back! Fall back!", "Break contact! Fall back!"], ""),
    (r"\b(?:follow|come with) me\b|\beveryone (?:on|to) me\b|\bcome (?:here|to me)\b|\b(?:regroup|group up|stick together|stay together)\b", ["On me!", "Squad, on me!"], ""),
    (r"\bwait (?:for (?:me|us)|here)\b|\bslow down\b|\bstay here\b|\bstop (?:here|moving)\b", ["Hold here.", "Hold up. Wait for me."], ""),
    (r"^(?:get|jump|hop) in(?:side)?(?: the (?:truck|car|vehicle|tank|btr|logi|helicopter|heli))?\W*$", ["Mount up!", "Mount up, we're moving!"], ""),
    (r"^(?:get|jump|hop) out(?: of the (?:truck|car|vehicle|tank|btr|logi|helicopter|heli))?\W*$", ["Dismount! Dismount!", "Everybody out!"], ""),
    (r"^(?:let's |lets )?(?:go|move|move out|hurry(?: up)?|run)(?:\W+(?:go|move|hurry(?: up)?|run))*\W*$", ["Move out!", "Move, move, move!"], ""),
    (r"^(?:go|move|push)(?: to the| on the)? left\W*$", ["Push left!", "Shift left!"], ""),
    (r"^(?:go|move|push)(?: to the| on the)? right\W*$", ["Push right!", "Shift right!"], ""),
    (r"\bspread out\b|\btoo close together\b|\bdon't (?:stack|bunch|group) up\b", ["Spread out! Watch your spacing!", "Open it up, don't bunch."], ""),
    (r"^(?:everyone |everybody )?(?:get down|take cover|hide|get (?:in|to) cover)\W*$", ["Get down!", "Take cover!"], ""),
    (r"\b(?:shut up|be quiet|stop talking|quiet please|too much talking)\b", ["Clear the net!", "Keep the net clear."], ""),
    (r"\b(?:everyone|everybody) listen\b|\blisten (?:up|everyone|everybody|to me)\b", ["Listen up!", "Listen up, here's the plan."], ""),
    (r"\b(?:i'm|we're|i am|we are|just) (?:on (?:my|our) way|coming|omw)\b|^on my way\W*$", ["On my way.", "Moving to you now."], ""),
    (r"^(?:i'm|we're|i am|we are) (?:here|there|ready|in place|set)\W*$|^ready\W*$", ["In position.", "Set. Ready when you are."], ""),
    (r"\b(?:don't|can't|cannot|do not) see (?:any(?:thing|one|body| enem(?:y|ies)| contacts?)|him|them|the enem(?:y|ies)|shit)\b" + NOT_SPECIFIC +
     r"|\bno ?(?:one|1|body)(?: is|'s)? here\b|\b(?:there's|there is) no ?(?:one|1|body)(?= (?:on|in|at|behind|near|north|south|east|west|to the)\b|\W*$)|\bno (?:enem(?:y|ies)|contacts?)\b" + NOT_SPECIFIC,
     ["No contact{dir}.", "Nothing seen{dir}."], ""),
    (r"\b(?:it's|it is|building is|area is|side is|we're|all|everything is) (?:all )?(?:clear|safe|empty)\b", ["Clear{dir}!", "All clear{dir}."], ""),
    (r"\bi (?:can )?see (?:him|them|it)\b|\bi (?:got|have) (?:eyes on )?(?:him|them) in (?:my )?sight", ["Eyes on.", "I've got eyes on."], ""),
    (r"\blost (?:him|them|sight)\b|\bhe's gone\b|\bwhere did (?:he|they) go\b", ["Lost visual.", "Lost him, keep looking."], ""),
    (r"\b(?:he|they|it|1)(?:'s|'re| is| are) (?:right |over |up |down )*there\b|^(?:right |over )there\W*$", ["Contact!"], 'Nobody can see where "there" is. Say which way.'),
    (r"\bhe(?:'s| is) (?:dead|down|killed)\b", ["He's down.", "One down."], ""),
    (r"\bthere(?:'s| is| are) (?:too many|so many|a lot|lots)(?: of (?:them|enem(?:y|ies)))?\W*$", ["Multiple contacts{dir}!", "They're all over us!"], "Say which way."),
    (r"\b(?:don't|do not) have (?:any |enough |more )?(?:ammo|bullets|mags)\b", ["I'm out! Need ammo{at}!", "Running dry, need a resupply{at}!"], ""),
    (r"^(?:shoot|kill|fire|open fire)(?: (?:him|them|it|at (?:him|them|it)))?\W*(?:(?:shoot|kill|fire)\b.*)?$", ["Open fire!", "Light 'em up!"], ""),
    (r"\b(?:mines|a mine|minefield|ieds?)\b", ["Mines{at}! Watch your step!", "Careful, mines{at}!"], ""),
    (r"\b(?:i'm|we're|i am|we are) (?:taking|going to take|driving|bringing|going to get|getting) (?:the |a )?logi\b", ["I'm on the logi run.", "Taking the logi, supplies coming."], ""),
    (r"\b(?:put|place|drop|set up|need|want) (?:a |the |your |down a )?rally\b", ["Get a rally down{at}!", "Drop a rally{at}."], ""),
]

# Shown when the prepare key is tapped. Each tap shows the next page.
QUICK = [
    ("ENEMY", "Which way, what, how far", ["Contact north! Tank, three hundred metres!", "Taking fire from the left!", "Enemy down!"]),
    ("HELP", "What you need, where you are", ["I'm hit! Need a medic!", "Pinned down! Need smoke!", "Need ammo!"]),
    ("TEAM", "Short and loud", ["On me!", "Moving up, cover me!", "Fall back! Fall back!"]),
    ("LOCAL", "Relaxed, for people around you", ["Heads up, tank on the right!", "I'm hit! Any medic around?", "Can you cover me?"]),
    ("RADIO", "What the words mean", ["Roger = I heard you", "Wilco = I heard you, doing it", "Say again = repeat that"]),
]
