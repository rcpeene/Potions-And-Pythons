# PoPy.py, Potions & Pythons by Ross Peene, 2022
# This file runs main() which loops, having the user and creatures take actions
# This file is dependent on Interpreter.py

import os
import sys
import traceback
from datetime import datetime

import Data
import Core
import Menu
import Interpreter



def nextRunLogPath():
	logDir = "./logs"
	os.makedirs(logDir,exist_ok=True)
	runLogs = [os.path.join(logDir,name) for name in os.listdir(logDir) \
		if name.startswith("game-") and name.endswith(".log")]
	runLogs.sort(key=os.path.getmtime)
	while len(runLogs) >= 10:
		os.remove(runLogs.pop(0))
	timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
	logPath = os.path.join(logDir,f"game-{timestamp}.log")
	duplicate = 1
	while os.path.exists(logPath):
		logPath = os.path.join(logDir,f"game-{timestamp}-{duplicate}.log")
		duplicate += 1
	return logPath




def main(testing=False):
	# sleep(3)
	# formatting the prompt window
	# os.system(f"mode con: lines={str(Data.TERMINAL_HEIGHT)} cols={str(Data.TERMINAL_WIDTH)}")
	os.system("title Potions ^& Pythons")
	os.system("color 0F")
	if "src" in os.getcwd(): os.chdir("..")

	if not testing:
		# run intro logo animation
		Menu.gameIntro()

		logger = Core.TeeLogger(nextRunLogPath())
		sys.stdin = logger
		sys.stdout = logger
		sys.stderr = logger

	# instantiate global objects Player, World, Game and run start-up
	Menu.mainMenu()

	# main input loop
	while True:
		# try:
		if Core.game.quit: return Menu.quit()
		Core.game.silent = False
		Core.game.whoseTurn = Core.player
		if not Core.player.isAlive(): 
			if not Menu.restart():
				return False
			continue

		# loop over all creatures and initiate their actions
		renderedCreatures = (room.allCreatures() for room in Core.game.renderedRooms())
		# unpack into single list
		creaturesToAct = [c for creatures in renderedCreatures for c in creatures]
		while creaturesToAct:
			if not Core.player.isAlive(): break
			# MVMT and SPD determine who acts next
			creature = max(creaturesToAct, key=lambda c: (c.MVMT(), c.SPD(), c.id))
			creaturesToAct.remove(creature)
			Core.game.whoseTurn = creature
			if creature.id not in Core.game.itemRegistry or creature.parent is None:
				continue
			if not creature.hasStatus(("asleep","dead")):
				if creature is Core.player:
					# take user input until player successfully performs an action
					while not Interpreter.interpret(): continue
					if Core.game.quit: return Menu.quit()
				else:
					creature.Act()

		if not Core.player.isAlive(): continue
		# cleanup before looping
		Core.game.whoseTurn = None
		# pass the time for all rooms and creatures
		Core.game.passTime()

		if not Core.player.isAlive(): continue
		# save game every so often just in case
		if Core.game.time >= Core.game.lastSave+20: Menu.quickSave("autosave")
		# except Exception as e:
		# 	if testing: raise e
		# 	Core.Print(f"\n\nAn error has occurred. The game will attempt to continue," \
		# 	" but you may want to restart.\nThe error message is as follows:\n")
		# 	traceback.print_exc()
		# 	Core.waitInput("\nPress any key to continue...")
		# 	# return Menu.quit()


if __name__ == "__main__":
	main()



################################################################################


# WATER AND LIQUIDS


# POURING, LEAKING, FILLING, DRAINING

# think about a broken water container or leaking/draining


# MIXING LIQUIDS

# pour multiple bottles of stuff into one pot
	# will need to use a method 'merge'
	# in a room, only merge if the items' combined sizes are 5% of room size or bigger?
		# this could theoreticlaly be extended to containers also
			# imagine a barrel of capacity 100, with two puddles of size 4?

		# what about adding plashes to rooms already made of liquid?
			# i guess this is the same as pouring a liquid out while in a plash

# there is basic single-ingredient crafting (put one item into machine get some output)
# there is mixture crafting (put multiple items, get some output)
# the most basic should be 'merge', when two items occupy the same space
	# not all items are mergeable
# ways of specifying/constraining input(s):
	# by name
	# by composition
	# by weight
	# outputs can take values from these input properties?
		# particularly, output weight can depend on input weight
	# can blacklist certain ingredients?
# for multi-ingredient crafting, ingredients need a priority order,
	# when not all ingredients are accounted for in crafting ingredients can specify defaults
		# crafting will look for the highest priority ingredient that has a default and choose that recipe

# add puddles, what about pouring liquid into plash? or adding plash to liquid room?
# try to lick/taste/smell a liquid room

# think about hiding, occupying pools. Items and Creatures.
# add an alert() method called during alarming actions (attacking, shouting,
	# singing, laughing, dancing, mounting); it should nullify most kinds of
	# hidden (see the "TODO: add alert() here" sites in Interpreter.py)
# test drinking an object when inv is full, see if bottle goes on ground
# hide/get in a body of water?
# "drink from the pond"
# add fishing
# add magic beans or food to pour stuff on

# when checking if canAdd, allow for checking for intended posture, not current posture?
# limit changePosture if theres not enough space?

# consider cross-tick oscillation of derived statuses: a cascade pair that keeps
	# undoing itself (onGain removes its own cause, onLoss restores it) would
	# flicker a status on/off once per tick; if this ever bites, the remedy is to
	# rerun the checks in flushStatusChecks until a pass changes nothing, with a
	# record of which hooks already fired spanning that whole rerun (so each
	# cascade acts once and the checks get the last word)

################################################################################

# BUG BACKLOG


################################################################################

# HOUSEKEEPING
# go through TODOs
# add tests and run them
# revise design doc

################################################################################


# FUTURE IMPROVEMENTS

# DROPPING, PUTTING, STEALING
# BUG: drop/put/throw crash on items nested in containers in inv: remove's exit is
	# canPass-gated and returns False but the verbs 'assert removed' (throw dies even
	# earlier at equipInHand's possession assert); fix: route throw through ObtainItem
	# and turn the asserts into polite refusals
# add 'hold' verb, make it take or equip?
# test "put on hat" and "put hat on"
# redo put to account for occupancy versus containment
	# consider "put maiden on horse" versus "put sword on table"
	# consider "put maiden in chest" versus "put sword in chest"
# BUG: putting snake in brook keeps it in room and adds it to brook
	# same for chest
# instead of always checking for hasattr("open"), use Container.canPass()
# consider if 'put item on ground' should actually redirect to drop or no
# refactor drop into a creature method?
# make sure Touch method is called when player 'takes' an item (unless they use a hook or smth?)
# try to pull creature off of its mount?
# add Steal
# implement steal
	# "take bird from earl"
# handle case when trying to Heft a creature thats already being carried,
	# warn player and ask if they want to proceed before the unequip everything
	# contest with enemy carrier?
# carried creatures should no longer be forced to start restrained;
	# an unrestrained carried creature that moves apart from its carrier just
	# terminates the carry relationship; for the player, prompt:
	# "You are being carried by {carrier}. Want to get down?"
# do a name query for plurals; if user tries to input plural; then chooseObject?
# add possession? (so you can say 'break goblin's sword', 'take his food')... these could be easily restructured as "break sword from goblin", "take food from him"
	# 'take goblins sword from him'
	# on second thought, using findObject with reqParent might be sufficient
		# checking for parent by removing the final s
# when catching, drop it if it inventory is full?

# MISCELLANEOUS FEATURES
# prevent softlock of rooms getting overcrowded with items so theres no vacancy
	# if a room gets too full, maybe intelligently eject objects to nearby rooms during passTime, or despawn worthless items
	# figure out what happens if theres a pit with no vacancy, and you fall into it. Do you get destroyed by displace()?
	# if a plash is big enough in the room, have it leak out to another room?
	# if you're banished then must reappear in a totally full room, we need a way to assign you to a new place
	# perhaps we need a 'shunt' mechanism which intelligently redirects objects to other rooms
# plot-critical destruction vs physics-accident destruction: the planned "destroy"
	# effect trigger (botnotes section 3) makes destruction a significant authored
	# event (e.g. the evil orb recording a world event when destroyed), but destroy()
	# is also reachable through unglamorous paths: despawn timers (passTime) and
	# displace()'s last-resort fallback silently destroy objects that fit nowhere.
	# a quest item could vanish -- and fire its world-altering trigger -- by physics
	# accident. find a way to prevent destruction due to displacement for significant
	# items: e.g. displacement routes to the room floor instead of destruction, or a
	# flag/rarity tier exempting plot items (rarity 6 "unique" is a candidate marker).
	# also decide whether despawn-destruction should fire the destroy trigger at all,
	# or only deliberate destruction (combat, explosions, scripts)
# handle keys that are destroyed or replaced: Lockbox.validate requires every
	# nonnegative keyid to resolve to a Key in the registry, so a destroyed key
	# leaves an unknown ID and a succession-replaced key (replaceID) leaves a
	# wrong-class object -- either way the next world load crashes validation.
	# options: soften validate to warn/prune, make lock-critical keys unbreakable
	# (durability -1), or update keyids at the destroy/replace chokepoints
# support one-way portals and multi-way portals? (several portals are are fully connected)
# add a 'cloud' class? A kind of plash which floats basically?
# give objects a event memory? So the first time you open a bottle you see:
# 	"The cork makes a 'thunk' sound", but you dont see that message after the first time?


# RANGED AND IMPACT
# consider if the player was super small, should they be prevented from getting on the table 
	# due to size?
	# probably if you're less than 1/10th the size of something then you need to be able to climb it-
	# in order to occupy it?

# readjust throw force formula; compare to STR or ATHL (shouldn't be able to throw heavier than you can have in inv, or more than you can carry in hands?
# launch narration hardcodes det='A'; a missile thrown from your own inventory should still read as 'your missile' (Throw removes it from inv before launch narrates, so the live determiner query comes up 'the')
# check if throwing a creature which has another riding it?
# knock stuff off of a table if it takes impact?
# add in projectile weapons?
# add range and ranged weapons???
# add in a whip or hook which is a projectile that allows you to grab an item?
# throw 'grappling hook' which creates a new passage?, throw up a cliff or across a gap
# consider how attacking with foot, head, mouth, hand, tail works
# add in "knockback"?, if you get hit on top of the cliff, have a chance to fall off?

# FIRE AND WOOD
# add damage type vulnerabilities and resistance, i.e. wood is weak to fire and slashing
	# for items, vulnerability just temporarily mitgates durability penalty to damage?
# add chopping tree
# add a "tree" item? item which can be climbed but isn't a passage
# add destroying objects with fire, burning creatures
# add a "torch" item which can be lit and put out, and lights up a dark room
# a "campfire" item which can be used to cook food and provide light
# if something is on fire (or other condition) when entering a room, say it

# FIGHTING AND EQUIPPING
# regulate attacking targets inside open containers with canPass (closed blocks; the weapon must fit the opening)
# try to 'knock over' and 'shove' items?
# redo the attack and auto equipping system
# try out using a creature as a weapon
# correctly factor DFNS into takeDamage (it should probably be in takeDamage method itself), but consider different damage source like collision and falling
# add fencing and wooden swords
# add in armor and shields and protection and test them
# add new weapons

# LOOKING AND HIDING
# THINGS THAT WE MAY WANT TO CONCEAL/SHOW BASED ON INVS:
	# small plashes, like droplets of wine
	# perhaps other small items?
	# of course covered objects/creatures
	# consider how glass objects work. can you look in/out of them when closed?
	# does glass work for cover? what about clear liquids?
# don't print contents of a container unless its open, and only open them when given "look in" rather than "look at"
# add room property which is description of directions ("look up", "look east", "look out", etc.)
# try "boom" effect. It will only effect current room/container (unless container breaks or is open?)
	# make sound events ("splash!" should be one)
# restrict Read to readable objects?
# determine when to print addStatus messages and removeStatus messages for creatures/items
# if describing something in own inventory, also print the lore tip in grey (or other color)
# Consider blindness
	# how would player even navigate rooms? They'd enter the room, see the room name-
		# and maybe get a brief or random summary of the smell and sound of things in the room?
		# could have a func which picks a few things and gets their smell or sound
		# BUT THEN, how will they input what they want to interact with......
			# just like 'go towards the smell?' 'attack forward'?
	# if we do blindness, every message would need an alternate message
	# either no message at all, or a message describing its sound or smell
	# some messages me of course appear both when blind or sighted.
# make items have an invisibility property? but what about if a missed projectile hits something invisible?
# make player.aware(I) method, which instead of using currentroom, checks if I in player.surroundings.objTree
	# replace references to currentroom with player.parent when needed
	# include hiding ability?
	# you are hiding (if in one)
# add 'open' to box descname when it is open
# add 'floating' to objects descname that are floating
# decide whether compressed occupant descriptions may conceal creatures among "things";
	# examining reveals them but consumes a turn, potentially letting those creatures attack
# do we always want to tell player that they can use an object for something? for instance,
	# > get in
	# 1. cracked mirror
	# 2. wine cask
	# What will you get in?
	#
	# This reveals that the mirror is a portal; 
	# 	information to the player they otherwise would not have had

# TIME AND SLEEP
# make sinceLastAte, sinceLast actual meters like hungriness and sleepiness, that rise or decay
	# for instance, so wrp doesn't randomly cause you to be hungry after eating
# make separate timer for mana regeneration
# make sound events wake you up
# add turn order, so you aren't the first to move when you enter a room, makes MVMT more useful
	# allow moving multiple times if you have enough speed? (maybe max 5 for vs 1 for slowest creature)
# refactor sleep into a method. right now, '\mbu sleep' has strange behavior
# add time to verbs?
# add action queue to sort initiative among rooms

# HOUSEKEEPING
# sift through TODOs
# add basic equipment and clothing items
# account for being restrained when doing stuff
# restructure map and revise tests
# add a coin purse? which holds your money? required to collect money?
# make a list of all possible uses and inputs for each action and systematically test them. Revise the world to accomodate them
# upgrade the text crawl in the title to resemble a snake
# create a curated list of verbs commands to show and separate out the complete list

# KNOWLEDGE
# what can knowledge do??
	# give you more dialogue options
	# show extra descriptive flavor text/stats
	# give you crafting recipes?? help you with spellcraft?
		# if you've never done it before your tinkering odds will be worse?
	# answer more definitions when player queries
# how does it differ from investigation?
	# maybe you get some extra description upon entering a room or interacting with an object?
		# 'the table creaks slightly... the ashes are still warm... etc'
	# investigation reveals hidden aspects of the environment, such as traps, concealed items
	# lets you identify creatures that are stealthing
	# investigation lets you detect lies (how?)
	# investigation reveals hidden properties of objects or creatures (like +2 STR or smth)
	# alter how mysterious names are shown ("The mysterious statue" vs "The malicious troll")
	# names should be gated by what the player has identified: unknown materials show
		# by appearance ("a bottle of green liquid"), known ones by name ("a green potion");
		# identification is per-material and permanent; parsing must accept both forms
	# vessel names should also be gated by perception: an opaque closed bottle names
		# its contents anyway ("a bottle of green potion", "a bottled fairy") -- it
		# probably shouldn't name unseen contents at all; open or transparent may;
		# decide alongside identification (for now naming stays generous)
# what gives you knowledge?
	# your knowledge score gives you broad knowledge benefits
	# gaining particular experiences/memories can grant more specific knowledge such as,
		# having spoken to particular NPC lines
		# having read a tome
		# having already cast a spell before/read the scroll
		# having interacted with the object or creature before?
		# having already crafted something successfully
	# however, just having experiences cannot
		# update most descriptive flavor texts and stats info

	# fill out glossary more, change definitions of some things to be more expository and fantastical
	# add knowledge/intelligence value for glossary, 
	# player only knows something if the term is in their "knowledge" set or their KNWL fits the requirement
	# perhaps don't allow crafting certain things without it in their glossary?
	# or add items to glossary through trial and error in crafting?

# CRAFTING
# add in a feature whereby an item, over time, eventually turns into something else
	# I'm thinking milk turning into spoiled milk
	# or something fermenting
	# perhaps this is a property of the material or some hidden status condition
# add in crafting recipes. Probably store this as a JSON?
# add cooking/brewing/crafting/tinkering
# ^^^sharpening/smithing items?
	# create system for 'recipes' with this
# protect rare items from certain kinds of damage/effects

# DIALOGUE
# allow for conditional replies. If both cases and replies are defined, only show replies whose cases are met
# fix/add Creature.isNaked or Player.isNaked
# add total traversal limit on dlog nodes?
# add link nodes and effect nodes to dialogue after all
	# for instance, continue conversation if a truesight person speaks to invisible player, or if a goddess spirit gives you blessing
	# maybe blessings actually would be the course of action of the NPC with which you speak... I guess, find a way to do that
# add dialect processor to tritepool output?

# CREATURE FORMS
# make Player a subclass of Humanoid
# main creature forms:
	# humanoid, quadruped, serpentine, insectoid, avian, aquatic, amorphous, tentacular
# handle posture for different forms
# right now it says "there is a python standing on a table"
# make limbs be objects in a organ list? so they can be target or chopped off?
# add creatures with many limbs (or can equip more than 2 weapons/shields)

# BEHAVIOR
# what if horse goes wild while riding it, doesn't obey your directions
# implement creature.Go
	# make sure they can't go if they're riding something dead or occupying something
# add Escape to creature behavior. Make sure that if they escape a container thats in an inventory, to put them in the room??
# make fear lowered by taking damage on player's turn, but make love go down if player does something they don't like (like restraining them)
# create system for behavior 'regimens'
# make sure creatures can see/select targets from open containers as well
# design persons and person behavior all of the RP system?
# add reactions to being healed or being attacked
# figure out animal behavior
# add monsters/monster behavior
# creatures attacking?
# improve attack tests
# figure out combat? attack items?
# examine output grammar/statements for lower level actions (in case non-player creatures do actions, we dont want it to print the same msgs), alter print to use G.print which depends on silent

# VERBS AND ACTIONS
# FLESH OUT MORE VERBS (and add items to go with them)
# add "insert the key into the lock"
# add a wait command (cant wait with enemies nearby, cuz they could just kill you)
# more switches, levers, buttons
# add douse function
# allow stats display to scroll?
# implement escape/run away

# CHARACTER CREATION
# add character creation/customization
# build: slender (+3 SPD), medium (+3 DEX), bulky (+3 CON)
# gender: male (+2 STR, +10 FEAR), female (+2 CHA, +10 LOVE), other (+2 LCK, +5 FEAR, +5 LOVE)
# age: young (+1 STM), mature (+1 INT), aged (+1 WIS), elderly (+1 FTH)
# hair color: black, brown, blonde, red, grey, no hair 
	# (maybe just cosmetic or maybe affects something minor/dialogue)
# character always has purple eyes?

# SPELLS AND MAGIC
# add some preliminary spells and add effects file
	# reevaluate effect functions, is there a way to reference a function by string?
	# how will amulet effects work??
	# add spells functions and fill in spells dict
	# added spell/effects tests

# add output effects to blessings and curses?
# slowness/swiftness already affects output speed
# perhaps brawniness makes text bold? weakness makes all lowercase?
# insanity -> make random words random colors? random prints like "You see a demon" Or weird whispering messages
# stupidity -> make text use dumb vocabulary? (would be difficult) (maybe remove any >6 word, replace with stuff and things)
# stupidity -> remove ability to see stats, remove glossary
# clumsiness -> trip randomly? jumping likely to fail, likely to drop stuff out of inventory, likely to fail crafting
# calamity -> ricochet always hits you, lightning strikes likely
# apathy might make all text white or light gray, perhaps you can't gain xp? make sensory information gone (taste, smell touch), makes sleeping much longer
# timidity make it not possible to meet new people?, don't do quest or colloquy
# illness, perhaps make it so that the player has random coughing fits or sneezes, heal half the rate?
# blind -> don't get a description of where you are, just a few hints (like "you feel grass under your feet"), 
	# just hearing creature sounds, 
	# some stuff like items breaking and taking damage you know
	# you can't see items in the room, but you can feel them if you search
	# maybe allow "feel something" and randomly select
	# during Go, just choose a random direction
# deaf -> bang doesn't affect you, and you can't talk to creatures

# add trading, buying, selling with npcs
# update design doc
# add a world map/record visited rooms


################################################################################


# OVERVIEW OF ITEM CLASSES AND SUBCLASSES:

# item
#	armor
#		helm
#		torso
#		legs
# 	bottle
#		potion
# 	box
#		lockbox
# 	compass
# 	controller
# 	door
# 	hand
# 	fixture
#		switch
#		table
# 	food
#		bread
#		etc other edible items
# 	foot
# 	mouth
# 	shard
#	shield
# 	weapon
#		sword
#		axe
#		polearm
#		club


### TYPES OF FEEDBACK:
# 1. execution errors; Errors which stop the game from running
# 2. failure of intention; Errors where player input result is interpreted in an unreasonable manner, leading to unexpected/nonsensical consequences.
# 3. failure of information; Errors where the player is not given enough information about what happened making the game difficult to understand.
# 4. failures of action; Errors where the player has difficulty figuring out how to do what they want to do. The game tells them they can't do something they think they should be able to.
# 5. grammatical failures; Errors where the text output is ungrammatical or awkwardly phrased.
# 6. failure of verisimilitude; Errors where the game mechanics behave in ways that are consistent and reliable, but absurd or at odds with reality (allowing the fantasy elements of the game world).
# 7. lack of polish; Errors where the game mechanics are fully functional, but not as user-friendly or enjoyable as they could be.
# 8. lack of gameplay content; Errors where the game is missing mechanics/features that would enhance the player's experience.
# 9. narrative/lore shortcomings; Missing story or environment elements that detract from the game's immersion or storytelling. Things the world lacks that would make it more interesting.
# 10. any other feedback