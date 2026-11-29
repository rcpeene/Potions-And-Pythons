# Interpreter.py
# This file contains the code to parse user input and execute player actions
# This file is dependent on Menu.py, Items.py, Creatures.py, Data.py, and Core.py
# and is a dependency of PoPy.py

# It consists of three main parts;
# 1. Interpreter functions	(functions to interpret user input)
# 2. Action functions	(action, shortaction, cheat functions called by interpret())
# 3. Action dicts		(dictionaries used to call action functions from)

from random import choice,randint
from bisect import insort
import traceback
import sys
import gc

import Data
import Core
import Menu
import Items
import Creatures
import Effects


helpCounter = 0
commandQueue = []

###########################
## INTERPRETER FUNCTIONS ##
###########################


# this is used to disambiguate user input when object name given is not specific enough
# takes the object name and list of matching objects
# prints the list of objects with labels to help the user distinguish them
# will return when user cancels or when they select an object by name or number
def chooseObject(name,objects,verb=None):
	if objects is None or len(objects) == 0:
		return None
	objects = list(set(objects))
	if len(objects) == 1:
		return objects[0]
	Core.Print()
	for n,obj in enumerate(objects):
		labels = []
		if isinstance(obj,Core.Creature):
			if not obj.isAlive():
				labels.append("dead")
			else:
				labels.append(f"{obj.hp} hp")
		if hasattr(obj,"parent"):
			if not isinstance(obj.parent,(type(None),Core.Room,Core.Player)):
				labels.append(obj.parent.name)
		if obj is Core.player:
			labels.append("you")
		elif isinstance(obj,Core.Room):
			labels.append("here")
		elif obj in getattr(obj.parent,"surfaces",[]):
			labels.append("here")
		elif obj in Core.celestials:
			labels.append("sky")
		elif obj in Core.player.carrying():
			labels.append("carrying")
		elif obj is Core.player.riding:
			labels.append("riding")
		elif obj in Core.player.gear.values():
			labels.append("equipped")
		elif obj in Core.player.objTree():
			labels.append("Inventory")
		elif getattr(obj,"determiner",None):
			labels.append(obj.determiner)

		strLabel = ""
		if len(labels) >= 1:
			for label in labels[:-1]:
				strLabel += label + ","
			strLabel = " (" + strLabel + labels[-1] + ")"

		Core.Print(f"{n+1}. {obj.nounPhrase()}{strLabel}",color="k")

	def acceptKey(inp):
		try:
			return objects[int(inp)-1]
		except:
			for obj in objects:
				if inp == obj.nounPhrase().lower():
					return obj

	prompt = f"\nWhich {name}{f' to {verb}' if verb else ''}?"
	choice = Core.InputLoop(prompt,acceptKey=acceptKey,
	refuseMsg="That is not one of the options.",color="w")
	return choice


# return an object in player inv or room based on player input
# gets a list of potential objects whose name matches the given user input term
# queryPlayer and queryRoom indicate which places to look for matching objects
# roomD and playerD are the 'degree' of the query.
# Look at Core.py objQuery for details on query degree
def findObject(term,verb=None,queryType="both",filter=None,roomD=0,playerD=2,
reqSource=None,silent=False,allowRooms=False,preferLocalTree=False):
	if term is None and not silent and verb is not None:
		term = getNoun(f"What will you {verb}?")
	if term in Data.cancels or term is None or term == "nothing":
		return None

	# allows for users to describe objects they possess
	mine = False
	if term.startswith("my "):
		term = term[3:]
		mine = True

	# aggregate potential matches across any relevant queries, keeping
	# query discovery order so resolution is deterministic
	matches = []
	if term in ("me","myself","player","self"):
		matches.append(Core.player)
	if queryType == "player" or queryType == "both":
		matches += Core.player.nameQuery(term,d=playerD)
	if queryType == "player":
		matches += [carried for carried in Core.player.carrying() \
			if Core.nameMatch(term,carried)]
	if queryType == "room" or queryType == "both":
		matches += Core.player.surroundings().nameQuery(term,d=roomD)
	if not allowRooms:
		matches = [match for match in matches if not isinstance(match,Core.Room)]
	if term in ("here","room","place","surroundings"):
		matches.append(Core.player.parent)
	# overlapping queries may find an object twice; keep first occurrences
	matches = list(dict.fromkeys(matches))

	# filter matches based on additional criteria
	if filter:
		matches = [match for match in matches if filter(match)]
	if reqSource:
		isMatch = lambda obj: Core.nameMatch(reqSource,obj.parent) or \
			Core.nameMatch(reqSource,obj.anchor())
		matches = [match for match in matches if isMatch(match)]
	if mine:
		isMatch = lambda obj: Core.player in obj.ancestors() or obj.determiner == "your"
		matches = [match for match in matches if isMatch(match)]
	if preferLocalTree:
		localTree = Core.player.parent.objTree(includeSelf=True)
		localMatches = [match for match in matches if match in localTree]
		if localMatches:
			matches = localMatches

	# some vessels may share a name with contents they embody (i.e green potion)
	# remove the inner contents in this case to avoid weird redundancies
	matches = [m for m in matches if not (m.parent in matches and \
		Core.hasMethod(m.parent,"embodies") and m.parent.embodies(m,term))]

	# if two items are practically identical, only keep one of them
	uniqueMatches = []
	for obj in matches:
		if not any(obj.objMatch(m) for m in uniqueMatches):
			uniqueMatches.append(obj)

	if len(uniqueMatches) > 1:
		return chooseObject(term,uniqueMatches,verb)
	elif len(uniqueMatches) == 1:
		return uniqueMatches[0]

	suffix = ""
	if not silent:
		if reqSource:
			det = "an" if reqSource[0] in Data.vowels else 'a'
			suffix += f" in {det} '{reqSource}'"
		if queryType == "player" or mine:
			suffix += " in your Inventory"
		elif queryType == "room":
			suffix += " in your surroundings"
		if queryType in ("room","both") and roomD <= 1:
			suffix += " that you can see"
		Core.Print(f"There is no '{term}'{suffix}.",color="k")
	return None


def refuseVerbDistance(verb,obj,describeTarget=True):
	if describeTarget:
		anchor = obj.anchor() if Core.hasMethod(obj,"anchor") else None
		if anchor is not None:
			targetPosition = obj.anchorDescription()
		elif getattr(obj,"immersed",None) is not None:
			targetPosition = f"{-obj} is in {-obj.immersed}"
		elif getattr(obj,"parent",None) is not None:
			targetPosition = f"{-obj} is {obj.parent.passprep} {-obj.parent}"
		else:
			targetPosition = f"{-obj} is elsewhere"
	recommendation = f" Try jumping to {obj.pronoun}." if verb == "get on" else ""
	message = f"You can't {verb} {-obj}; you're {Core.player.position()}"
	if describeTarget:
		message += f", and {targetPosition}"
	Core.Print(f"{message}.{recommendation}")
	return True


def enforceVerbScope(verb,obj,permitAnchor=True,permitParent=False,permitSelf=False,
permitDistance=False,permitOutside=False,tool=None):
	if obj is None:
		return True
	parent = Core.player.parent
	if obj not in parent.objTree(includeSelf=True):
		Core.Print(f"You can't {verb} {-obj}, you're {parent.passprep} {-parent}.")
		return True
	if not permitAnchor and obj is Core.player.anchor():
		if obj in Core.player.parent.surfaces:
			Core.Print(f"You can't {verb} {-obj}.")
			return True
		Core.Print(f"You're {Core.player.position()}, you can't {verb} {obj.pronoun}.")
		return True
		# if obj is Core.player.rider: # TODO, what if a bird is riding on your shoulder?
		# 	Core.Print(f"You can't {verb} {-obj}, {obj.pronoun} is on you.")
		# 	return True
	# sometimes parent is also anchor. In this case, permitAnchor takes precedence.
	if not permitParent and obj is parent:
		Core.Print(f"You can't {verb} {-obj}, you're {parent.passprep} {parent.pronoun}.")
		return True
	if not permitOutside and obj is not parent:
		# each container between obj and the player blocks interaction if
		# closed, creature-held, larger than the player, or too narrow for
		# the reaching tool (by default, a hand)
		if tool is None:
			handSize = Core.min1(Core.player.Size()//8)
			tool = Items.Hand("hand","",handSize,-1,None,determiner="your")
		barrier = obj.parent
		while barrier not in (parent,Core.player,None):
			prep = getattr(barrier,"passprep","in")
			if isinstance(barrier,Core.Creature):
				Core.Print(f"You can't {verb} {-obj}, {-barrier} has {obj.pronoun}.")
				return True
			if getattr(barrier,"closed",False):
				Core.Print(f"You can't {verb} {-obj}, {-barrier} is closed.")
				return True
			if barrier.Size() > Core.player.Size():
				Core.Print(f"You can't {verb} {-obj},",obj/
				f"is {prep} {-barrier} and you're not.")
				return True
			if Core.hasMethod(barrier,"canPass") and \
			not barrier.canPass(tool,silent=True):
				Core.Print(f"You can't {verb} {-obj}; " \
					f"{-tool} can't fit {prep} {-barrier}.")
				return True
			barrier = barrier.parent
	if not permitSelf and obj is Core.player:
		Core.Print(f"You can't {verb} yourself.")
		return True
	if not permitDistance:
		anchor = Core.player.anchor()
		if anchor in Core.player.parent.surfaces + (None,):
			anchor = Core.player.parent
		# objects anchored on the player's own anchor are within reach
		playerAnchor = Core.player.anchor()
		objAnchor = obj.anchor() if Core.hasMethod(obj,"anchor") else None
		coAnchored = playerAnchor is not None and objAnchor is playerAnchor
		if obj not in anchor.objTree(includeSelf=True) and not coAnchored:
			return refuseVerbDistance(verb,obj)
		if obj not in (parent,Core.player.anchor()) and \
		obj not in Core.player.objTree(includeSelf=True) and \
		obj is not Core.player.immersed:
			objImmersion = getattr(obj,"immersed",None)
			objContext = obj.immersionContext()
			if objImmersion is not Core.player.immersed or \
			objContext is not Core.player.immersionContext():
				describeTarget = objImmersion is not None or objContext is not None
				return refuseVerbDistance(verb,obj,describeTarget=describeTarget)

	if Core.player.parent.ceiling:
		if obj in Core.player.parent.ceiling.objTree(includeSelf=True):
			if Core.player.Size() < Core.player.parent.Size() // 2:
				if not Core.player.hasStatus(("clingfast","flying")):
					Core.Print(f"You can't {verb} {-obj}, it is too high.")
					return True
	if obj in Core.celestials:
		Core.Print(f"You can't {verb} {-obj},", obj/"is much too far away.")
		return True
	return False


# checks if a noun refers to a room, an object in the world or on the player...
# or an action verb, an in-game definition or a miscellaneous expression
def isMeaningful(noun):
	if noun in Core.world or \
	noun in actions or \
	noun in statcommands or \
	noun in Data.glossaryXrefs or \
	noun in Data.glossary or \
	noun in Data.miscexpressions or \
	noun in Data.hellos or \
	noun in Data.goodbyes or \
	noun in Data.prepositions or \
	noun in Items.factory or \
	noun in Creatures.factory or \
	noun in Core.game.currentroom.allDirs() or \
	Core.game.inWorld(noun) or \
	Core.player.nameQuery(noun):
		return True
	return False


# remove a grammatical leading article while preserving meaningful proper names
def stripDeterminer(term):
	words = term.split()
	if len(words) > 1 and words[0] in ("a","an","the"):
		withoutDeterminer = " ".join(words[1:])
		if isMeaningful(withoutDeterminer):
			return withoutDeterminer
	return term


# combines multiple words into single terms that appear to be a meaningful term
# returns the command after any relevant words are joined into one term
# e.g. ["attack","green","python"] -> ["attack","green python"]
# this algorithm favors the meaningful terms with the most words
def nounify(command):
	# i is the index of the starting word
	i = 0
	while i < len(command):
		# j is the index of the ending word
		j = i+1
		while j < len(command):
			possibleNoun = " ".join(command[i:j+1])
			if isMeaningful(possibleNoun) or command[i] == "my":
				# replace elements with joined term element
				command[i:j+1] = [stripDeterminer(possibleNoun)]
				j = i+1
			else:
				j += 1
		i += 1
	return command


# iterates over the command list and splits compound words into separate words
def decompose(command):
	i = 0
	while i < len(command):
		word = command[i]
		if word in Data.compounds:
			newwords = Data.compounds[word]
			command[i:i+1] = newwords
		else:
			i += 1
	return command


# splits a list based on the presence of particular elements as delimiters
def splitList(lst,delims):
	if lst is None or len(lst) == 0:
		return [[]]
	result = []
	current = []
	i = 0
	while i < len(lst):
		if lst[i] in delims:
			# skip all consecutive delimiters
			while i < len(lst) and lst[i] in delims:
				i += 1
			if current:
				result.append(current)
				current = []
		else:
			current.append(lst[i])
			i += 1
	if current:
		result.append(current)
	return result


# if the term is a given pronoun, returns the name of the object that
# matches the pronoun in the Game class. intended to return a "best guess"
def replacePronoun(term):
	obj = None
	if term == "it":
		obj = Core.game.it
	elif term in ("she","her"):
		obj = Core.game.she
	elif term in ("he","him"):
		obj = Core.game.he
	elif term in ("they","them"):
		obj = Core.game.they
	if obj is None:
		return term
	return obj.nounPhrase()


# takes and validates user input
def read(prompt,storeRawCmd=False):
	Core.flushInput()
	rawcommand = Core.InputLock(prompt,low=False)
	# for convenience, save raw command in game object
	if storeRawCmd:
		Core.game.lastRawCommand = rawcommand.split()
	return rawcommand


# processes it into a command form usable by interpret(),
# returns a list of words without capitals, symbols, or articles
# nounify() joins words that may only be meaningful as one term
def tokenize(command,allowSequence=True):
	# lowercase-ify the sentence command, copy it excluding symbols
	purecommand = "".join([i for i in command if i not in Data.symbols]).lower()
	# split command into list of words, but combine words that seem to be single terms
	splitcommand = nounify(purecommand.split())	
	# split compound words that ought to be two separate words for parsing
	splitcommand = decompose(splitcommand)
	# remove articles and determiners (and other superfluous words)
	finalcommand = [word for word in splitcommand if word not in Data.superfluous]
	if not allowSequence:
		return finalcommand
	# allow for multiple sequential commands separated by 'and' or 'then'
	seqcommands = splitList(finalcommand,("and","then"))
	commandQueue.extend(seqcommands[1:])
	return seqcommands[0]


def getNoun(prompt):
	return " ".join(tokenize(read(prompt),allowSequence=False))


def parse(cmdInput):
	dobj = None
	iobj = None
	prep = None

	# iterates through the input and assigns terms
	# based on their position relative to the other terms present
	for term in cmdInput:
		# preposition is defined if the term is a known preposition
		if term in Data.prepositions and prep is None:
			prep = term
		# direct object is defined if prep and dobj havent been found yet
		elif prep is None and dobj is None:
			dobj = term
		# indirect object is defined if a prep or dobj has been found
		else:
			iobj = term

	dobj = replacePronoun(dobj)
	iobj = replacePronoun(iobj)
	# some directions map to None, we want to avoid these
	if Data.directions.get(prep,None):
		prep = Data.directions[prep]

	return dobj,iobj,prep


# called in interpret() when a command fails, it simply recurs interpret(), and...
# prints a helpful message if user has provided invalid input 3 or more times
# n is the number of times interpret() has recurred
def promptHelp(msg,tip=None):
	global helpCounter
	if tip is None: tip = "Type 'help' for instructions."
	commandQueue.clear()
	if msg != "":
		Core.Print(msg,color="k")
	helpCounter += 1
	if helpCounter >= 3:
		Core.Print(tip,color="k")
	return False


def dispatchShortCommand(command,verb):
	# 'cast' may be a regular action rather than a shortcommand
	if verb == "cast" and len(command) != 1:
		return Cast(*parse(command[1:]))
	if len(command) != 1:
		return promptHelp(f"The '{verb}' command can only be one word.")
	elif verb == "here":
		Core.player.parent.describe()
	elif verb == "room":
		Core.game.currentroom.describe()
	elif verb in ("clear","cls"):
		Core.clearScreen()
	elif verb in Data.hellos:
		return Hello()
	elif verb in Data.goodbyes:
		return Goodbye()
	elif verb in Data.laughs:
		return Laugh()
	elif verb == "quit":
		return Quit()
	elif verb in Data.abilities:
		Core.player.printAbility(verb.upper())
	elif verb in Data.traits:
		Core.player.printTraits(verb)
	elif verb in Data.colors:
		Core.Print(verb.title()+".", color=Data.colors[verb])
	else:
		statcommands[verb](Core.player)
	return False


# the primary endpoint of the interpreter module
# its purpose is to parse and execute user input
# it is called on infinite loop until it returns True
# it returns True only when the player performs some action
def interpret():
	global helpCounter
	if not Core.player.isAlive():
		return True
	if commandQueue:
		queuedInput = commandQueue.pop(0)
		Core.waitInput("\n& " + " ".join(queuedInput),end="",color="k")
		Core.Print()
		command = queuedInput
	else:
		rawCommand = read("\n\nWhat will you do?",storeRawCmd=True)
		if rawCommand.startswith("\\\\"): # shortcut for a no-op
			return False
		command = tokenize(rawCommand)
	if len(command) == 0:
		return promptHelp("Command not understood.")
	verb = command[0]	# verb is always first word

	# handle cases with special verb commands
	if verb.startswith("\\") or verb in cheatcodes:
		commandQueue.clear()
		if verb not in cheatcodes:
			Core.Print(command,color='k')
			return False
		Core.Print(verb,color='k')
		return cheatcodes[verb](Core.game.lastRawCommand)
	elif verb in shortcommands:
		return dispatchShortCommand(command,verb)
	elif verb not in actions:
		return promptHelp(f"'{verb}' is not a valid verb.")

	dobj,iobj,prep = parse(command[1:])
	# this line calls the action function using the 'actions' dict
	actionCompleted = actions[verb](dobj,iobj,prep)
	# if action didn't succeed, return False
	if not actionCompleted:
		commandQueue.clear()
		return False
	helpCounter = 0
	return True




##########################################
## CHEATCODES AND DEV COMMAND FUNCTIONS ##
##########################################

def Diagnostic(command):
	gc.collect()
	sizes = [sys.getsizeof(obj) for obj in Core.game.itemRegistry.values()]
	sizes.extend([sys.getsizeof(obj) for obj in Core.world.values()])
	sizes.append(sys.getsizeof(Core.player))
	sizes.append(sys.getsizeof(Core.world))
	sizes.append(sys.getsizeof(Core.game))
	pythonsizes = [sys.getsizeof(obj) for obj in gc.get_objects()]

	objInfo = lambda objects: [(sys.getsizeof(obj),type(obj),repr(obj)[:50]) \
	for obj in objects]

	gameObjects = list(Core.game.itemRegistry.values()) + list(Core.world.values()) + \
	[Core.player,Core.world,Core.game]
	gameObjInfo = objInfo(gameObjects)
	gameObjSizes = [info[0] for info in gameObjInfo]
	print(f"Number of objects in registry: {len(Core.game.itemRegistry)}")
	print(f"Number of rooms in world: {len(Core.world)}")
	print(f"Game object sizes (min, avg, max): {min(gameObjSizes)}b," \
	f" {sum(gameObjSizes)//len(gameObjSizes)}b, {max(gameObjSizes)}b")
	print(f"Largest game object: {max(gameObjInfo,key=lambda x:x[0])}")
	print(f"Memory used by game objects: {sum(gameObjSizes)}b")

	pyObjInfo = objInfo(gc.get_objects())
	pyObjSizes = [info[0] for info in pyObjInfo]
	print(f"Total number of python objects: {len(pyObjSizes)}")
	print(f"All python object sizes (min, avg, max): {min(pyObjSizes)}b," \
	f" {sum(pyObjSizes)//len(pyObjSizes)}b, {max(pyObjSizes)}b")
	print(f"Largest python object: {max(pyObjInfo,key=lambda x:x[0])}")
	print(f"Approximate total memory usage: {sum(pyObjSizes)}b")


def Evaluate(command):
	if len(command) < 2:
		Core.Print("Error: No code given",color="k")
		return
	code = " ".join(command[1:])
	try:
		fo = findObject # for convenience when executing quick code
		player, world, game = Core.player, Core.world, Core.game
		room = game.currentroom
		Core.Print(eval(code),color="k")
	except Exception as e:
		Core.Print("Error: Code was unable to be executed.",color="k")
		Core.Print(traceback.format_exc(),color="k",delay=0)


def Check(command):
	assert len(command) >= 2, "No check expression given"
	code = " ".join(command[1:])
	def raises(exception,func):
		try:
			func()
		except exception:
			return True
		return False
	context = globals() | {"fo":findObject,"player":Core.player,"world":Core.world,
		"game":Core.game,"room":Core.game.currentroom,"raises":raises}
	assert eval(code,context), f"Check failed: {code}"


def Execute(command):
	if len(command) < 2:
		Core.Print("Error: No code given",color="k")
		return
	code = " ".join(command[1:])
	try:
		fo = findObject # for convenience when executing quick code
		player, world, game = Core.player, Core.world, Core.game
		room = game.currentroom
		exec(code)
	except Exception as e:
		Core.Print("Error: Code was unable to be executed.",color="k")
		Core.Print(traceback.format_exc(),color="k",delay=0)


def Expell(command):
	if len(command) < 2:
		Core.Print("Error: no condition given",color="k")
		return
	condname = " ".join(command[1:])
	Core.player.removeStatus(condname)


def Fortify(command):
	obj = Core.player
	if len(command) > 1:
		objname = " ".join(command[1:])
		obj = findObject(objname,"fortify",playerD=3,roomD=3)
	if obj is None:
		Core.Print("Error: Object not found",color="k")
		return
	Core.Print(f"Fortifying {-obj}.",color="k")
	if Core.hasMethod(obj,"heal"):
		obj.heal(1000)
	if Core.hasMethod(obj,"resurge"):
		obj.resurge(1000)
	if hasattr(obj,"lastAte"):
		obj.lastAte = Core.game.time
	if hasattr(obj,"lastSlept"):
		obj.lastSlept = Core.game.time
	# debuffs are red-colored, unprefixed conditions (curses are distinct)
	for cond in obj.conditions():
		if cond.color == "r" and not cond.prefix:
			obj.removeStatus(cond.name)
	obj.checkStatus()


def Get(command):
	if len(command) < 2:
		Core.Print("Error: No object name given",color="k")
		return

	objname = command[1].lower()
	if len(command) == 3:
		attrname = command[2]

	if objname in ("g","game"): obj = Core.game
	elif objname in ("w","world"): obj = Core.world
	elif objname in Core.world: obj = Core.world[objname]
	else: obj = findObject(objname,"get",playerD=3,roomD=3)
	if obj is None:
		Core.Print("Error: Object not found",color="k")
		return

	if len(command) < 3:
		Core.Print(obj,color="k")
	else:
		try:
			Core.Print(getattr(obj,attrname),color="k")
		except:
			Core.Print("Error: Attribute does not exist",color="k")


def Grow(command):
	val = 3
	obj = Core.player
	if len(command) == 2:
		objname = " ".join(command[1:])
		obj = findObject(objname,"grow",playerD=3,roomD=3)
	elif len(command) > 2:
		objname = " ".join(command[1:-1])
		obj = findObject(objname,"grow",playerD=3,roomD=3)
		val = int(command[-1])
	if obj is None:
		Core.Print("Error: Object not found",color="k")
		return
	newweight = min(obj.weight*val, obj.parent.Size())
	if newweight > obj.parent.Size():
		Core.Print(f"{+obj} can't get any bigger.",color="k")
		return
	Core.Print(f"Growing {-obj} to weight {newweight}.",color="k")
	obj.weight = Core.min1(newweight)
	Core.player.checkStatus()


def Honor(command):
	obj = Core.player
	if len(command) > 1:
		objname = " ".join(command[1:])
		obj = findObject(objname,"honor",playerD=3,roomD=3)
	if obj is None:
		Core.Print("Error: Object not found",color="k")
		return
	if Core.hasMethod(obj,"updateLove"):
		obj.updateLove(100)
	if Core.hasMethod(obj,"updateFear"):
		obj.updateFear(100)
	if Core.hasMethod(obj,"updateReputation"):
		obj.updateReputation(100)


def Imbue(command):
	objname = "self"
	duration = None
	if len(command) < 2:
		Core.Print("Error: No status condition given",color="k")
		return
	if len(command) == 2:
		condname = command[1]
	elif len(command) == 3:
		condname = command[2]
		objname = command[1]
	else:
		condname = command[-2]
		duration = command[-1]	
		objname = " ".join(command[1:-2])

	obj = findObject(objname,"imbue",playerD=3,roomD=3)
	if obj is None:
		Core.Print("Error: Object not found",color="k")
		return

	if duration is not None:
		try:
			duration = int(duration)
		except:
			Core.Print("Error: Duration not number",color="k")
			return

	obj.addStatus(condname,dur=duration)


def Learn(command):
	if len(command) < 2:
		Core.Print("Error: No xp value given",color="k")
		return
	try:
		Core.player.gainxp(int(command[1]))
	except ValueError:
		Core.Print(f"Error: Value not number {command[1]}",color="k")


def Lob(command):
	if len(command) < 2:
		Core.Print("Error: no object name given",color="k")
		return
	if len(command) < 3:
		Core.Print("Error: no target given",color="k")
		return

	prep = "at"
	objname = command[1].lower()
	# dir, dest, or passage
	path = " ".join(command[2:]).lower()
	missile = findObject(objname,"get",playerD=3,roomD=3)
	if missile is None:
		Core.Print("Error: Object not found",color="k")
		return

	if path in Data.directions:
		path = Data.directions[path]
	for dir, dest in Core.player.parent.links.items():
		if path in (dir,dest.name.lower()):
			target = dest
			prep = "to"
			break
	else:
		target = findObject(path,"launch at",playerD=3,roomD=3)
	if target is None:
		Core.Print("Error: target not found",color="k")
		return False

	if getattr(missile,"carrier",None):
		missile.carrier.removeCarry(missile,silent=True,drop=False)
	if getattr(missile,"riding",None):
		missile.removeRiding(silent=True)
	if getattr(missile,"platform",None):
		missile.removePlatform()
	if isinstance(missile.parent,Core.Creature):
		owner = missile.parent
		if not owner.parent.canAdd(missile):
			return False
		owner.remove(missile,silent=True)
		entered = owner.parent.enter(missile)
		assert entered, f"Failed to launch {missile} after successful admission check"
	missile = missile.asProjectile()
	Core.Print(f"{+missile} is launched {prep} {-target}.",color="k")
	return missile.launch(50,100,Core.player,target)


def Mode(command):
	if len(command) < 2:
		Core.Print("Error: No mode value given",color="k")
		return
	try:
		Core.game.mode = int(command[1])
		Core.Print("Mode set to " + str(Core.game.mode),color="k")
	except:
		Core.Print(f"Error: Value not number {command[1]}",color="k")


def Pypot(command):
	if len(command) < 2:
		Core.Print("Error: No money value given",color="k")
		return
	try:
		money = int(command[1])
		money = Core.min0(money)
		Core.player.updateMoney(money)
	except:
		Core.Print("Error: Value not number",color="k")


def Set(command):
	if len(command) < 2:
		Core.Print("Error: No object name given",color="k")
		return
	if len(command) < 3:
		Core.Print("Error: No attribute name given",color="k")
		return
	if len(command) < 4:
		Core.Print("Error: No value given",color="k")
		return

	objname = command[1].lower()
	attrname = command[2]
	value = " ".join(command[3:])
	try: value = int(value)
	except:
		pass
	if value in ("true","True"): value = True
	if value in ("false","False"): value = False

	if objname in ("g","game"): obj = Core.game
	elif objname in ("w","world"): obj = Core.world
	else: obj = findObject(command[1],"set",playerD=3,roomD=3)

	if obj is None: return False
	try:
		getattr(obj,attrname)
	except:
		Core.Print(f"{obj} has no attribute {attrname}",color="k")
		return False
	if type(getattr(obj,attrname)) is int and type(value) is not int:
		Core.Print(f"Can't set {attrname} to {value}."
		f" Attribute {attrname} is an integer",color="k")
		return False
	Core.Print(f"Setting {obj}.{attrname} to {value}",color="k")
	setattr(obj,attrname,value)
	if isinstance(obj,Core.Creature):
		obj.checkStatus()


def Shrink(command):
	val = 3
	obj = Core.player
	if len(command) == 2:
		objname = " ".join(command[1:])
		obj = findObject(objname,"shrink",playerD=3,roomD=3)
	elif len(command) > 2:
		objname = " ".join(command[1:-1])
		obj = findObject(objname,"shrink",playerD=3,roomD=3)
		try:
			val = int(command[-1])
		except:
			Core.Print("Value not number",color="k")
			return
	if obj is None:
		Core.Print("Error: Object not found",color="k")
		return
	if obj.weight <= 1:
		Core.Print(f"{+obj} can't get any smaller.",color="k")
		return
	newweight = Core.min1(obj.weight // val)
	Core.Print(f"Shrinking {-obj} to weight {newweight}.",color="k")
	obj.weight = newweight
	Core.player.checkStatus()


def Spawn(command):
	if len(command) < 2:
		Core.Print("Error: no object given",color="k")
	objname = " ".join(command[1:])
	if objname in Creatures.factory or objname in Items.factory:
		obj = objname
	else:
		try:
			obj = eval(objname)
			if not isinstance(obj,Core.Item):
				raise TypeError
		except Exception as e:
			Core.Print("Error: Object could not be instantiated:",color="k")
			Core.Print(e,color="k")
			return False
	Effects.spawnObject(obj)


def Teleport(command):
	if len(command) < 2:
		Core.Print("Error: no location given",color="k")
		return
	location = " ".join(command[1:]).lower()
	if location in Core.world:
		Core.player.teleport(Core.world[location])
	else:
		Core.Print("Location not in world",color="k")


def Test(command):
	Core.Print(Core.player,color="k")
	return True


def Warp(command):
	if len(command) < 2:
		Core.Print("Error: no warp value given",color="k")
		return
	try:
		t = int(command[1])
	except:
		Core.Print("Value not number",color="k")
		return
	Core.game.silent = True
	Core.Print(f"Warping {t}",color="k")
	Core.game.passTime(t)
	return Time()


def Zap(command):
	if len(command) < 2:
		Core.Print("Error: no object given",color="k")
		return
	objname = " ".join(command[1:])
	if objname == "all":
		key = lambda x: not (isinstance(x,(Core.Player,Core.Fixture)) or \
		Core.player in x.ancestors())
		matches = Core.player.surroundings().query(key=key,d=3)
	elif objname in ("me","myself","player","self"):
		matches = [Core.player]
	else:
		key = lambda obj: Core.nameMatch(objname, obj)
		matches = Core.game.queryRooms(key=key)
	# Core.Print(f"Zapped objects: {len(matches)}",color="k")
	for obj in matches:
		if isinstance(obj,Core.Creature):
			obj.death()
		elif isinstance(obj,Core.Item):
			obj.breaks()




#######################################
## SHORTACTION AND RELATED FUNCTIONS ##
#######################################


def Commands(*args):
	Core.flushInput()
	Core.clearScreen()
	Core.Print("Short Commands (May only be one word)",color="k")
	shortcommands = sorted(tuple(key for key in statcommands.keys() if key not in Data.emoticons) + Data.traits + Data.abilities)
	Core.columnPrint(shortcommands,10,10,color="k")
	Core.Print("\nVerb Commands (Does not include cheat codes and secret commands)",
	color="k")
	Core.columnPrint(actions.keys(),10,10,color="k")
	Core.Print("\nDuring the game, type 'info' for information on the game and" \
	" how to play.",color="k")
	Core.waitInput()
	Core.clearScreen()


def Cough(*args):
	Core.Print("Ahem...",color="y")


def Cry(*args): Core.Print("A single tear sheds from your eye.")


def Dance(*args):
	# TODO: add alert() here
	Core.Print("You bust down a boogie.",color="m")


def Examples(*args):
	Core.clearScreen()
	Core.Print(Data.examples,color="k",delay=0)
	Core.waitInput()
	Core.clearScreen()


def Exits(*args):
	for key, val in Core.player.parent.allLinks().items():
		Core.Print(f"{key}:	{val}",color="k")


def Goodbye(*args):
	goodbye = choice(list(Data.goodbyes))
	Core.Print(f'"{goodbye.title()}"',color="y")


def Hello(*args):
	hello = choice(list(Data.hellos))
	Core.Print(f'"{hello.title()}"',color="y")


def Laugh(*args):
	Core.Print('"HAHAHAHAHA!"',color="y")
	# TODO: add alert() here


def Quit(*args):
	if Core.yesno("Are you sure you want to quit? (Anything unsaved will be lost)",
	color="k",delay=0):
		Core.game.quit = True
		return True


def Shout(*args): 
	Core.Print('"AHHHHHHHHHH"',color="y")
	# TODO: add alert() here


def Sing(*args):
	Core.Print('"Falalalaaaa"',color="y")
	# TODO: add alert() here


def Smile(*args):
	Core.Print("You smile.")


def Time(*args):
	Core.Print("Time:",Core.game.time,color="k")
	Core.Print(f"It is the hour of the {Core.game.hour()}.",color="k")


def Where(*args):
	allLinks = Core.player.parent.allLinks(d=0)
	dirExits = [link[0] for link in allLinks]
	portalExits = [link[1].name for link in allLinks if link[1] is not None]
	displayDirs = dirExits + portalExits
	if not Core.player.canNavigate():
		displayDirs = ["???" if d in Data.cardinals else d for d in displayDirs]
	if Core.game.prevroom in Core.player.parent.allLinks().values():
		displayDirs.append("back")
	Core.Print("You could go...")
	for d in sorted(set(displayDirs)):
		Core.Print(d,color="k")
	if "???" in displayDirs:
		Core.Print("You're not sure which way is which...\nTry a cardinal direction.")


def Wink(*args):
	Core.Print("You wink!",color="m")


def Yawn(*args):
	return Sleep(None,None,None) if Core.yesno("Do you want to sleep?") else None




##################################
## ACTION AND RELATED FUNCTIONS ##
##################################


def Attack(dobj,iobj,prep,target=None,weapon=None,weapon2=None):
	if prep not in ("using","with",None):
		return promptHelp("Command not understood.")

	if iobj is None:
		if len(Core.player.weapons()) == 0:
			iobj = "fist"
		elif Core.player.gear["right"] == Core.EmptyGear() and \
		Core.player.gear["left"] == Core.EmptyGear():
			iobj = getNoun("What will you attack with?")
			if iobj in Data.cancels: return False
	if iobj is not None and iobj.startswith("my "):
		iobj = iobj[3:]

	print(dobj,iobj,prep)
	# assigning weapons based on input and what is in player's hand
	if weapon is None and weapon2 is not None:
		weapon, weapon2 = weapon2, None
	if iobj in ("fist","hand"):
		Core.player.unequip("right")
		weapon = Items.Hand("hand","",4,-1,None,determiner="your")
	elif iobj in ("foot","leg"):
		weapon = Items.Foot("foot","",6,-1,None,determiner="your")
	elif iobj in ("mouth","teeth"):
		weapon = Items.Mouth("mouth","",4,-1,None,determiner="your")
	elif iobj is not None:
		if weapon is None:
			_, weapon = Core.player.inGear(iobj)
		if weapon is None:
			weapons = Core.player.inInv(iobj)
			if len(weapons) == 0: Core.Print(f"There is no '{iobj}' in your Inventory.",
			color="k")
			elif len(weapons) == 1: weapon = weapons[0]
			else: weapon = chooseObject(iobj,weapons)
			if weapon is None: return False
	else:
		if Core.player.gear["right"] != Core.EmptyGear():
			weapon = Core.player.gear["right"]
		elif Core.player.gear["left"] != Core.EmptyGear():
			weapon = Core.player.gear["right"]
	print(dobj,iobj,prep,target,weapon,weapon2)

	if target is None:
		target = findObject(dobj,"attack","room",preferLocalTree=True)
		if target is None: return False
	# TODO: if weapon is ranged, then redirect to Shoot here
	Core.game.setPronouns(target)
	if enforceVerbScope("attack",target,permitParent=True,\
	permitOutside=True,permitSelf=True): 
		return False
	# TODO: add alert() here

	stowed = False
	if isinstance(weapon,(Items.Foot,Items.Mouth)):
		stowed = True
		stowedweapons = (Core.player.weapon, Core.player.weapon2)
	if not isinstance(weapon,(Items.Hand,Items.Foot,Items.Mouth)):
		Core.player.equipInHand(weapon)
	weaponPhrase = -weapon
	if not isinstance(weapon,Core.Weapon):
		weapon = weapon.asWeapon()

	targetPhrase = target.reflexive() if target is Core.player else -target
	Core.Print(f"You attack {targetPhrase} with {weaponPhrase}.",color="o")
	if isinstance(target,Core.Creature): Core.player.attackCreature(target)
	elif isinstance(target,Core.Item): Core.player.attackItem(target)
	if stowed: Core.player.weapon,Core.player.weapon2 = stowedweapons
	return True


def Bite(dobj,iobj,prep):
	if prep is not None:
		return promptHelp("Command not understood.")
	I = findObject(dobj,"bite",preferLocalTree=True)
	if I is None: return False
	if enforceVerbScope("bite",I): return False
	Core.game.setPronouns(I)
	if Core.hasMethod(I,"consume"):
		I.consume(Core.player)
		return True
	else:
		return Attack(dobj,"mouth",prep,target=I)

	# make sure to add tasting it as well here
	# TODO: if u add the ability to "bite" items, maybe actually damage them...
	# if their durability is low enough or smth. Maybe append the item's...
	# description to include "it has a bite taken out of it"
	# perhaps if player swallows something inedible, take damage?


def Break(dobj,iobj,prep):
	# TODO: potentially just redirect this func to attack, idk
	if prep not in ("using","with",None):
		return promptHelp("Command not understood.")
	# TODO: maybe figure out times when you will just break, not attack?
	# for instance though, a window should be attacked
	I = findObject(dobj,"break",preferLocalTree=True)
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("break",I): return False

	if not Core.hasMethod(I,"breaks"):
		Core.Print(f"You can't break {-I}.")
		return False
	Core.Print(f"You try to break {-I}.")
	return Core.player.attackItem(I)


def Caress(dobj,iobj,prep):
	if prep not in ("using","with",None):
		return promptHelp("Command not understood.")
	# TODO: include iobj validation

	I = findObject(dobj,"caress",preferLocalTree=True)
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("caress",I,permitSelf=True,permitParent=True): return False

	if Core.hasMethod(I,"caress"):
		return I.caress(Core.player)
	if Core.hasMethod(I,"touch"):
		return I.touch(Core.player)

	Core.Print(I.Texture())
	return True


# this is not intended to be called directly from Parse
# but rather from the Take action function
def CarryCreature(creature):
	Core.game.setPronouns(creature)
	if enforceVerbScope("carry",creature): return False
	carrying = Core.player.carrying()

	if creature in carrying:
		Core.Print(f"You're already carrying {-creature}.")
		return False
	if not isinstance(creature,Core.Creature):
		Core.Print(f"You can't carry {-creature}")
		return False
	plan = Core.player.planCarrySlots(creature,forceUnequip=True)
	if plan is None:
		Core.Print("You don't have enough free hands to carry that creature.")
		return False

	consequences = []
	if plan["unequip"]:
		consequences.append(Core.listObjects("unequip ",plan["unequip"]))
	if plan["drop"]:
		consequences.append(Core.listObjects("drop ",plan["drop"]))
	if consequences:
		changes = " and ".join(consequences)
		question = f"Carrying {-creature} will {changes}. Proceed?"
		if not Core.yesno(question):
			return False

	if not Core.player.Heft(creature,forceUnequip=True):
		return False
	Core.Print(f"You are carrying {-creature}.")
	return True


def Cast(dobj,iobj,prep):
	if prep not in ("at","on","onto","upon",None):
		return promptHelp("Command not understood.")

	if dobj is None:
		dobj = getNoun("What spell will you cast?")
		if dobj in Data.cancels: return False
	if dobj not in Core.player.spells:
		Core.Print(f"You don't know a spell called '{dobj}'.",color="k")
		return False
	if dobj not in Effects.spells:
		# this shouldn't happen
		Core.Print("That spell doesn't exist.",color="k")
		return False

	target = None
	if prep is not None:
		target = findObject(iobj,f"cast {prep}","room")
		if target is None:
			return False

	return Effects.spells[dobj](target)


def Catch(dobj,iobj,prep):
	Core.Print("catching")


def Climb(dobj,iobj,prep):
	if prep not in ("down","in","into","inside","on","onto","out","off","under","up",
	"upon",None):
		return promptHelp("Command not understood.")
	verbprep = "on" if prep is None else prep

	if dobj is None: dobj = iobj
	# surfacesHere = (Core.player.parent,) + Core.player.parent.surfaces
	# if any(Core.nameMatch(dobj,o) for o in surfacesHere):
	if dobj == "here":
		dobj = getNoun(f"What will you climb {verbprep} here?")
	M = findObject(dobj,f"climb {verbprep}","room",preferLocalTree=True)
	if M is None: return False
	Core.game.setPronouns(M)
	if enforceVerbScope(f"climb {verbprep}",M,permitParent=True,
	permitDistance=Core.player.riding is not None): return False

	# prevents absurdity of climbing onto a small item
	if M.Size() < Core.player.Size() // 5:
		Core.Print(f"{+M} is too small to climb {prep}.")
		return False
	elif isinstance(M,Core.Portal):
		return M.traverse(Core.player,dir=prep,verb="climb")
	elif prep in ("down","off","out"):
		return Dismount(dobj,iobj,prep)
	else:
		return Mount(dobj,iobj,prep,M=M)


def Close(dobj,iobj,prep):
	if prep is not None:
		return promptHelp("Command not understood.")

	I = findObject(dobj,"close",preferLocalTree=True)
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("close",I,permitParent=True): return False

	if not Core.hasMethod(I,"close"):
		Core.Print(f"{+I} doesn't close.")
		return False
	if I.closed:
		Core.Print(f"{+I} is already closed.")
		return False
	I.close(Core.player)
	return True


def Craft(dobj,iobj,prep):
	Core.Print("crafting")


def Cross(dobj,iobj,prep):
	Core.Print("crossing")


def Crouch(dobj,iobj,prep):
	if prep not in ("at","behind","below","beneath","by","in","inside","into","near",
	"on","onto","under","upon",None):
		return promptHelp("Command not understood.")
	if dobj is None:
		dobj = iobj

	if (dobj,prep) == (None,None):
		if Core.player.posture() == "crouching":
			Core.Print("You are already crouching.")
			return False

	if Core.player.anchor() is None:
		prep = "on"
	if prep is not None and dobj is None:
		dobj = getNoun(f"What will you crouch {prep}?")
		if dobj in Data.cancels: return False
	elif prep is None and dobj is not None:
		prep = "on"

	if prep in ("below","beneath","behind","under"):
		return Hide(dobj,iobj,prep,posture="crouch")
	elif prep in ("on","onto","upon","in","inside","into"):
		M = findObject(dobj,f"crouch {prep}","room",preferLocalTree=True)
		if M is None: return False
		Core.game.setPronouns(M)
		return Mount(dobj,iobj,prep,M=M,posture="crouch")
	elif prep in ("at","by","near"):
		obj = findObject(dobj,f"crouch {prep}","room",preferLocalTree=True)
		if enforceVerbScope(f"crouch {prep}",obj): return False
		Core.Print("You are there.")
	Core.player.changePosture("crouch")
	return True


def Cut(dobj,iobj,prep):
	Core.Print("cuting")


def Define(dobj,iobj,prep):
	if iobj is not None or prep is not None:
		return promptHelp("Can only define one word at once.")
	if dobj is None:
		dobj = getNoun("What term would you like defined?")
		if dobj in Data.cancels: return False

	if Core.player.hasStatus("stupidity"):
		Core.Print("You have the curse of stupidity. You don't know anything!")
		return False
	if dobj in Data.glossaryXrefs:
		dobj = Data.glossaryXrefs[dobj]
	if dobj in Data.glossary:
		Core.Print("\n"+Data.glossary[dobj])
		return True
	elif dobj in Items.factory:
		Core.Print(Items.factory[dobj]().desc)
		return True
	elif dobj in Creatures.factory:
		Core.Print(Creatures.factory[dobj]().desc)
		return True
	elif Core.game.inWorld(dobj):
		return Look(dobj,iobj,prep)
	elif dobj == Core.player.name.lower():
		Core.Print(f"\n{Core.player.name}\nThat is you!")
		return True
	Core.Print(f"'{dobj}' is not in the glossary.",color="k")
	return False


def Describe(dobj,iobj,prep):
	if iobj is not None or prep is not None:
		return promptHelp("Can only describe one thing at once.")

	D = findObject(dobj,"have described")
	if D is None: return False
	Core.game.setPronouns(D)

	D.describe()
	return True


def Dismount(dobj,iobj,prep,posture=None):
	if prep not in ("d","down","from","of","off","out","out of",None):
		return promptHelp("Command not understood.")

	if Core.player.anchor() in (None,Core.player.parent.floor):
		if Core.player.posture() != "standing":
			return Stand(None,None,None)
		return promptHelp(f"You're not on anything.")

	if iobj is not None:
		dobj = iobj
	if dobj is not None:
		if dobj.startswith("my "):
			dobj = dobj[3:]
		matches = Core.player.surroundings().nameQuery(dobj)
		if Core.player.anchor() not in matches:
			Core.Print(f"You're not on a '{dobj}'",color="k")
			return False

	Core.player.Dismount(posture=posture)
	Core.game.setPronouns(Core.player.riding)
	return True


def Dive(dobj,iobj,prep):
	if Core.player.riding:
		return Go(dobj,iobj,"down")
	if Core.player.immersed is not None:
		return Swim(dobj,iobj,"down")
	return Jump(dobj,iobj,"into")


def Do(dobj,iobj,prep):
	Core.Print("doing")


def Dodge(dobj,iobj,prep):
	Core.Print("dodgeing")


def Doff(dobj,iobj,prep):
	if prep is not None:
		return promptHelp("Command not understood")
	if dobj is None:
		dobj = getNoun("What do you want to doff?")
		if dobj in Data.cancels: return False

	slot, I = Core.player.inGear(dobj)
	if I is None or not isinstance(I,Core.Armor):
		Core.Print(f"You aren't wearing a '{dobj}'.")
		return False
	Core.game.setPronouns(I)

	Core.Print(f"You doff {-I}.")
	Core.player.unequip(slot,silent=True)
	return True


def Don(dobj,iobj,prep):
	if prep not in ("on","onto","over","to",None):
		return promptHelp("Command not understood.")

	if prep is None:
		prep = "on"
	I = findObject(dobj,"don","player")
	if I is None: return False
	Core.game.setPronouns(I)

	displayName = -I
	if not isinstance(I,Core.Armor):
		Core.Print(f"You cannot wear {displayName}.")
		return False
	if I in Core.player.gear.values():
		Core.Print(f"You are already wearing {displayName}.")
		return False
	if iobj and iobj not in Core.player.gear: 
		Core.Print(f"You aren't able to equip to '{iobj}'.")
		return False
	if iobj not in I.slots and iobj is not None:
		Core.Print(f"You cannot wear {-I} {prep} your {iobj}.")
		return False
	if not Core.player.equipArmor(I,iobj):
		return False
	Core.Print(f"You don {displayName}.")
	return True


def Drink(dobj,iobj,prep):
	if prep not in ("from","using","with",None):
		return promptHelp("Command not understood.")
	# a bare 'drink from Y' just drinks from Y
	if prep == "from" and dobj is None:
		dobj = iobj
		iobj = None

	# 'drink X from Y': X must actually be in Y, though Y still
	# decides what comes out (see Bottle.imbibe)
	if prep == "from" and iobj is not None:
		I = findObject(dobj,"drink",reqSource=iobj,preferLocalTree=True)
	else:
		I = findObject(dobj,"drink",preferLocalTree=True)
	if I is None: return False

	# if target is not a container but is in a container,
	# assume the intent is to drink from enclosing container
	target = None
	if I.parent is not None and I.parent is not Core.player.parent and \
	not isinstance(I,Core.Container) and Core.hasMethod(I.parent,"imbibe"):
		target = I
		I = I.parent

	Core.game.setPronouns(I)
	if enforceVerbScope("drink",I,permitAnchor=False): return False

	if not Core.hasMethod(I,"imbibe"):
		Core.Print(f"You can't drink {-I}.")
		return False
	# drinking from a corked bottle uncorks it first
	if getattr(I,"closed",False) and not I.open(Core.player):
		return False
	I.imbibe(Core.player,intent=target)
	return True


def Drop(dobj,iobj,prep,I=None):
	if prep not in ("down","into","off",None):
		return Put(dobj,iobj,prep)
	if prep is None:
		prep = "down"

	if I is None: I = findObject(dobj,"drop","player")
	if I is None: return False
	Core.game.setPronouns(I)

	if isinstance(I,Core.Compass) and Core.player.countCompasses() == 1:
		q = "Are you sure you want to lose your compass? You might get lost!"
		if not Core.yesno(q):
			return False

	if iobj is not None:
		R = findObject(iobj,f"drop {prep}","room",preferLocalTree=True)
		if R is None: return False
		if enforceVerbScope(f"drop {prep}",R,permitParent=True): return False
		if isinstance(R,Core.Portal) and "down" in R.links:
			if getattr(R,"open",True):
				if not Core.player.parent.canAdd(I):
					Core.Print(f"You can't drop {-I}. There's not enough room.")
					return False
				Core.Print(f"You drop {-I} {prep} {-R}.")
				if isinstance(I,Core.Creature):
					Core.player.removeCarry(I,drop=False)
				else:
					removed = Core.player.remove(I)
					assert removed, f"Failed to remove {I} from the player's Inventory"
					entered = Core.player.parent.enter(I)
					assert entered, f"Failed to drop {I} after successful admission check"
				return R.transfer(I)
			else:
				Core.Print(f"{+R} is closed.")
				return False
		elif not Core.hasMethod(R,"add"):
			Core.Print(f"You can't drop {-I} {prep} {-R}.")
			return False

	if isinstance(I,Core.Creature):
		Core.player.removeCarry(I,drop=True)
	elif not Core.player.parent.canAdd(I) and I not in Core.player.parent.contents():
		Core.Print(f"You can't drop {-I}. There's not enough room.")
		return False
	else:
		Core.Print(f"You drop {-I}.")
		removed = Core.player.remove(I)
		assert removed, f"Failed to remove {I} from the player's Inventory"
		entered = Core.player.parent.enter(I)
		assert entered, f"Failed to drop {I} after successful admission check"
	return True


def Dump(dobj,iobj,prep):
	if prep not in ("in","into","inside","on","onto","out","upon",None):
		return promptHelp("Command not understood.")

	I = findObject(dobj,"dump","player")
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("dump",I): return False

	if Core.hasMethod(I,"pour"):
		return Pour(dobj,iobj,prep,I=I)
	else:
		return Drop(dobj,iobj,prep,I=I)


def Eat(dobj,iobj,prep):
	if prep not in ("using","with",None):
		return promptHelp("Command not understood.")

	I = findObject(dobj,"eat",preferLocalTree=True)
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("eat",I,permitAnchor=False): return False

	if not Core.hasMethod(I,"consume"):
		Core.Print(f"You can't eat {-I}.")
		return False

	# a vessel must be open, and its opening must admit the food
	oldParent = I.parent
	if getattr(oldParent,"closed",False) and not oldParent.open(Core.player):
		return False
	if Core.hasMethod(oldParent,"canPass") and not oldParent.canPass(I):
		return False

	I.consume(Core.player)
	return True


def Enter(dobj,iobj,prep):
	return Go(dobj,iobj,"in")


def Equip(dobj,iobj,prep):
	if prep is not None:
		return promptHelp("Command not understood.")

	if dobj is None:
		dobj = getNoun("What would you like to equip?")
		if dobj in Data.cancels:
			return False
	if dobj.startswith("my "):
		dobj = dobj[3:]

	# uses inInv instead of findObject because we only want top level of inv tree
	matches = Core.player.inInv(dobj)
	if len(matches) == 0:
		Core.Print(f"There is no '{dobj}' in your Inventory",color="k")
	I = chooseObject(dobj,matches)
	if I is None: 
		return False
	Core.game.setPronouns(I)

	if I in Core.player.gear.values():
		Core.Print(f"{+I} is already equipped.")
		return False
	# if item is armor, equip it as armor, otherwise, equip it in hand
	if isinstance(I,Core.Armor):
		equipped = Core.player.equipArmor(I)
	else:
		equipped = Core.player.equipInHand(I)
	if not equipped:
		return False
	Core.Print(f"You equip {-I}.")
	return True


def Escape(dobj,iobj,prep):
	Core.Print("escapeing")


def Exit(dobj,iobj,prep):
	# TODO: make 'get out' and 'get off' work more generally based on passprep or smth?
	# if not isinstance(Core.player.platform, (Core.Surface,type(None))):
	if dobj in ("here",None) and "out" in Core.player.parent.allDirs():
		return Go("out",iobj,prep)
	if Core.player.anchor() not in (None,Core.player.parent.floor):
		if Core.nameMatch(dobj, Core.player.platform) or dobj is None:
			return Dismount(dobj,iobj,prep)
		return Go(dobj,iobj,"out")
	if len(Core.player.parent.allLinks()) == 0:
		dir,portal = Core.player.parent.allLinks().keys()[0]
		return Go(dir,getattr(portal,"name",None),None)
	return Go(dobj,iobj,"out")


def Feed(dobj,iobj,prep):
	Core.Print("feeding")


def Fill(dobj,iobj,prep):
	Core.Print("filling")


def Find(dobj,iobj,prep):
	Core.Print("finding")


def Fish(dobj,iobj,prep):
	Core.Print("fishing")


def Fly(dobj,iobj,prep):
	if not Core.player.hasStatus("flying"):
		if "fly" not in Core.player.spells:
			Core.Print("You can't fly.")
			return False
		print("Casting fly here.")
		return Cast("fly",None,None)
	if Core.player.posture() != "floating":
		Core.player.removePlatform()
	return Go(dobj,iobj,prep)


def Follow(dobj,iobj,prep):
	Core.Print("following")


def Fuck(dobj,iobj,prep):
	Core.Print("There's a time and place for everything, but not now.")


def Give(dobj,iobj,prep):
	if prep not in ("to","over",None):
		return promptHelp("Command not understood.")

	if prep is None:
		dobj,iobj = iobj,dobj
	I = findObject(dobj,"give","player")
	if I is None:
		return False
	if enforceVerbScope("give",I,permitAnchor=False): return False

	if iobj is None:
		iobj = getNoun("Who will you give to?")
		if iobj in Data.cancels:
			return False
	C = findObject(iobj,"room",preferLocalTree=True)
	if C is None:
		return False
	if enforceVerbScope("give to",C,permitAnchor=False): return False

	Core.game.setPronouns(C)
	if Core.hasMethod(C,"offer"):
		return C.offer(I)
	else:
		Core.Print(f"You can't give to {-C}")
		return False


# called when the user wants to go "up" or "down"
def GoVertical(dir,passage=None,dobj=None):
	# print(dir,passage,dobj)
	# assert (dir,passage) in Core.player.parent.allLinks()
	newroom = None
	goer = Core.player.riding if Core.player.riding else Core.player
	floor = getattr(Core.player.parent,"floor",None)
	if dir == "down" and passage is None and floor is not None and \
	floor.material().liquid and goer.hasStatus("waterwalking") and \
	goer.immersed is None:
		Core.Print(goer+f"can't go down through the {floor.composition} while waterwalking.")
		return False
	if goer.hasStatus("flying"):
		newroom = Core.player.parent.allLinks()[dir,passage]
		Core.waitInput(goer+f"flies {dir}!")
	elif goer.hasStatus("submerged") and passage is None:
		if not goer.canSwim():
			Core.Print(f"{+goer} can't go {dir},",(goer-"isn't able to swim!"))
			return False
		newroom = Core.player.parent.allLinks()[dir,passage]
		Core.waitInput(goer+f"swims {dir}.")
	if newroom is not None:
		goPosture()
		if passage is not None:
			return Core.player.changeLocation(passage.getNewLocation(dir=dir))
		return Core.player.changeLocation(newroom)

	hasUpPassage = any(d == "up" for (d,p) in Core.player.parent.allLinks() if p)
	if passage is None and dir == "up" and dir in Core.player.parent.links:
		if hasUpPassage:
			dobj = getNoun("What will you go up?")
			passage = findObject(dobj,"go up","room")
			if passage is None:
				return False

	if passage is None and dir in Core.player.parent.links:
		goPosture()
		return Core.player.changeLocation(Core.player.parent.getNewLocation(dir))
	elif passage is None and dobj is not None:
		Core.Print(f"There is no '{dobj}' to go {dir} here.",color="k")
		return False
	elif passage is None:
		passage = findObject("",f"go {dir}","room")
		if passage is None:
			return False
	if Core.hasMethod(passage,"traverse"):
		Core.game.setPronouns(passage)
		goPosture()
		return passage.traverse(Core.player,dir)
	else:
		Core.Print(f"{+passage} can't be traversed.")
		return False


# infers direction, destination, and passage (if they exist) from input terms
def parseGo(dobj,iobj,prep):
	dir,dest,passage = None,None,None
	# we will mark terms when they are assigned to dir,dest,passage
	termsMatched = {t:False for t in (dobj,iobj,prep)}
	parentLinks = Core.player.parent.allLinks(d=0)
	cancelledAction = False

	matchTerm = lambda t1, t2: t1 == t2
	matchObj = lambda t, obj: Core.nameMatch(t, obj)

	# Match each input term to at most one navigation role.
	terms = (dobj,iobj,prep)
	def matchRole(candidates,matchKey):
		for term in terms:
			if term is None or termsMatched[term]:
				continue
			for candidate in candidates:
				if matchKey(term,candidate):
					termsMatched[term] = True
					return candidate
		return None

	directions = tuple(linkDir for linkDir,passage in parentLinks)
	passages = tuple(passage for linkDir,passage in parentLinks if passage is not None)
	destinations = tuple(parentLinks.values())
	# Resolve roles in a fixed order so link iteration cannot change their priority.
	dir = matchRole(directions,matchTerm)
	passage = matchRole(passages,matchObj)
	dest = matchRole(destinations,matchObj)

	# if a term wasn't assigned above and is assigned by any of the following checks, 
	# it will fail during Go()
	# we try to assign anyway to ensure clear errors are given for ambiguous input

	# assign dir if unassigned
	if dir in Data.directions: dir = Data.directions[dir]
	for term in (dobj,iobj):
		if dir is None and term in Data.directions.values():
			dir = term
			termsMatched[term] = True
	if dir is None: dir = prep

	# assign passage if unassigned
	passages = []
	termMaybePassage = lambda t: not (t is None or matchTerm(t,dir) or matchObj(t,dest))
	for term in (dobj,iobj):
		if passage is None and termMaybePassage(term):
			passages = Core.player.surroundings().nameQuery(term,d=1)
			termsMatched[term] = len(passages) > 0

	# if going 'out', try to filter passages to objects player is 'inside'
	if dir == "out" and len(passages) > 1:
		goer = Core.player.riding if Core.player.riding else Core.player
		exitSources = set(Core.player.anchors() + Core.player.ancestors() +
			goer.anchors() + goer.ancestors())
		exitSources.update(filter(None,(Core.player.immersed,goer.immersed)))
		preferred = [target for target in passages if target in exitSources]
		if preferred:
			passages = preferred

	# if multiple passages matched, ask which one
	if len(passages) == 1:
		passage = passages.pop()
	elif len(passages) > 1:
		passage = chooseObject("way",passages,"go")
		if passage is None:
			cancelledAction = True

	# assign dest if unassigned
	# happens after assigning passage so passage takes precedence when names conflict
	for term in (dobj,iobj):
		if dest is None and Core.nameMatch(term,Core.player.parent):
			dest = Core.player.parent
			termsMatched[term] = True

	# ensure given dobj and iobj were parsed and matched to something
	for term, matched in termsMatched.items():
		if not matched and term not in (prep,None):
			promptHelp(f"There is no '{term}' here.")
			return None,None,None,True
	return dir,dest,passage,cancelledAction


def goPosture():
	# previously we limited movement instead of automatically standing up
	# this caused issues when laying/sitting in a Plash
	if not Core.player.riding and Core.player.posture() in ("laying","sitting"):
		Core.player.changePosture("standing")
		Core.waitInput()


def limitGo(dir=None):
	# if Core.player.anchor() not in (Core.player.parent.floor, Core.player.riding):
	# 	Core.Print(f"You can't go anywhere, you are {Core.player.position()}.")
	# 	return True
	mount = Core.player.riding
	if mount:
		for cond in mount.conditions():
			if cond.immobile:
				spurRec = ""
				if cond.name in ("laying","sitting"):
					spurRec = f" Try to spur {mount.pronoun}."
				Core.Print(f"You can't go anywhere, you are riding {-mount}" \
				f" which is {cond.name}.{spurRec}")
				Core.game.setPronouns(mount)
				return True
	else:
		for cond in Core.player.conditions():
			if cond.immobile:
				Core.Print(f"You can't go anywhere, you are {cond.name}.")
				return True

	goer = Core.player.riding if Core.player.riding else Core.player
	immersionSource = goer.immersed
	if isinstance(immersionSource,Core.Portal) and \
	dir not in set(immersionSource.links) | \
	{"in","on","through","out",immersionSource.passprep,
	getattr(immersionSource,"exitprep","out")}:
		Core.Print(f"You need to get out of {-immersionSource} first.")
		return True

	return False


# parses user input to determine the intended direction, destination, and/or
# passage. Then calls either traverse or changelocation accordingly
def Go(dobj,iobj,prep):
	tip = "Type 'where' for a list of destinations."
	preps = ("above","across","away","away from","by","down","through","to","toward",
	"up","in","inside","into","near","on","onto","out","over",None)
	if prep in ("to","toward","away","away from"):
		prep = None
	if (dobj,iobj,prep) == (None,None,None):
		dobj,iobj,prep = parse(tokenize(read("Where will you go?")))
	if dobj in Data.cancels: return False
	if dobj in ("back","backward","backwards"):
		dobj = Core.game.prevroom.name.lower()
	if dobj in ("ahead","forth","forward","forwards"):
		dobj = getNoun("In which direction?")
	if prep in ("behind","below","beneath","under"):
		return Hide(dobj,iobj,prep)
	if prep in ("on","onto","upon"):
		return Mount(dobj,iobj,prep)
	if prep in ("by","near","at"):
		return Stand(dobj,iobj,prep)
	if dobj is None and iobj is not None: dobj,iobj = iobj,dobj

	# if any terms are abbreviations for a direction, expand them
	dobj,iobj,prep = map(Core.expandDir,[dobj,iobj,prep])
	if prep not in preps or (dobj,iobj,prep) == (None,None,None):
		return promptHelp("Command not understood.",tip=tip)

	locRemind = ""
	if Core.player.parent is not Core.game.currentroom:
		locRemind = f" You are in {~Core.player.parent}."
	# get dir, dest, and passage and validate them
	dir,dest,passage,cancelledAction = parseGo(dobj,iobj,prep)
	if cancelledAction:
		return False
	# print(dir,dest,passage)
	if (dir,dest,passage) == (None,None,None):
		if dobj is None: dobj = iobj
		if dobj is None:
			return promptHelp(f"There is no way '{prep}' here.{locRemind}",tip=tip)
		else:
			return promptHelp(f"There is no '{dobj}' here.{locRemind}",tip=tip)
	# we want to do the 'there is no __' message before the limitGo message
	if limitGo(dir):
		return False
	if dir is None and dest is not None:
		dir,passage = Core.player.parent.getDirPortalPair(dest.name.lower())

	# An immersed Portal controls navigation until the player exits it.
	goer = Core.player.riding if Core.player.riding else Core.player
	immersionSource = goer.immersed
	if isinstance(immersionSource,Core.Portal) and \
	passage in (None,immersionSource) and dest in (None,immersionSource):
		if dir == "out" and isinstance(Core.player.parent,Core.Container) and \
		Core.player.parent.requiredImmersion(goer) is immersionSource:
			return Core.player.parent.traverse(Core.player,dir="out")
		Core.game.setPronouns(immersionSource)
		goPosture()
		return immersionSource.traverse(Core.player,dir=dir)
	# print(dir,dest,passage)
	if (dest,passage) == (None,None):
		if dir in Core.player.parent.links:
			if isinstance(Core.player.parent,Core.Room):
				dest = Core.player.parent.links[dir]
			else:
				passage = Core.player.parent
		if dir == "out" and len(Core.player.parent.allDests()) == 1:
			dir = None
			passage = list(Core.player.parent.allLinks().keys())[0][1]
			dest = list(Core.player.parent.allLinks().values())[0]
	if passage is None and isinstance(Core.player.parent,Core.Portal):
		passage = Core.player.parent
	# print(dir,dest,passage)
	if (dest,passage) == (None,None) and dir not in Core.player.parent.links:
		passages = Core.player.parent.getPortalsFromDir(dir)
		passage = chooseObject("way",passages,"go")
		# this means player cancelled the choice
		if len(passages) > 0 and passage is None:
			return False
	# print(dir,dest,passage)
	if (dest,passage) == (None,None):
		return promptHelp(f"There is no exit leading '{dir}' here.{locRemind}",tip=tip)
	if passage is None and Core.player.parent is dest:
		Core.Print(f"You are already there!")
		return False
	# if dir is not None and passage is not None and dir not in passage.links:
	# 	return promptHelp(f"{+passage} has no exit leading '{dir}'.",tip=tip)

	# call one of three functions to actually change rooms
	# depends if they go normally, traverse a passage, or go vertically
	if dir in ("up","down"):
		return GoVertical(dir,passage,dobj)
	# if just passage is given
	if passage is not None:
		Core.game.setPronouns(passage)
		if not Core.hasMethod(passage,"traverse"):
			Core.Print(f"{+passage} cannot be traversed.")
			return False
		goPosture()
		return passage.traverse(Core.player,dir)
	# if just dest given
	if dest is not None:
		goPosture()
		return Core.player.changeLocation(dest)
	return promptHelp(f"There is no exit leading to a '{dobj}' here.{locRemind}",tip=tip)


def Hide(dobj,iobj,prep,I=None,posture=None):
	if prep not in ("behind","below","beneath","in","inside","under",None):
		return promptHelp("Command not understood.")
	if prep is None: prep = "behind"
	if posture is None:
		posture = "crouch"

	if Core.player.riding is not None:
		Core.Print(f"You can't hide, you are riding {~Core.player.riding}")
		return False
	if isinstance(Core.player.carrier,Core.Creature):
		Core.Print(f"You can't hide, you are being carried by {~Core.player.carrier}")
		return False

	if dobj is None: dobj = iobj
	if I is None:
		I = findObject(dobj,f"hide {prep}","room",preferLocalTree=True)
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope(f"hide {prep}",I,permitParent=True): return False

	if (prep == "under" and I.canSubmerge(Core.player)):
		prep = "in"
	if prep in ("in","inside"):
		if not isinstance(I,Core.Container):
			Core.Print(f"You can't get {prep} {-I}.")
			return False
		if I.traverse(Core.player,dir=prep,verb="hide"):
			if not getattr(I,"closed",True):
				I.close(Core.player)
			if I is Core.player.parent and I.canSubmerge(Core.player):
				Core.player.Submerge()
			return True
		return False

	return Core.player.Hide(I,posture=posture)


def Ignite(dobj,iobj,prep):
	Core.Print("igniteing")


def Insert(dobj,iobj,prep):
	Core.Print("inserting")


def JumpFrom(dobj,iobj,prep):
	print(dobj,iobj,prep)
	if prep not in ("across","around","behind","below","beneath","by","d","down","from",
	"in","inside","into","near","off","on","onto","over","through","to","toward","u",
	"under","up","upon",None):
		return promptHelp("Command not understood.")
	if Core.player.posture() not in ("standing","crouching") or not Core.player.anchor():
		Core.Print("You need to be standing to jump.")
		return False
	if Core.player.riding is None:
		for cond in Core.player.conditions():
			if cond.immobile:
				Core.Print(f"You can't jump, you are {cond.name}.")
				return False
	if dobj is not None and not Core.nameMatch(dobj,Core.player.anchor()):
		Core.Print(f"You're not on a '{dobj}'",color="k")
		return False
	newdobj = iobj
	if newdobj is None:
		newdobj = getNoun(f"What will you jump to?")
	return Jump(newdobj,None,"to")


def Jump(dobj,iobj,prep):
	if prep not in ("across","around","behind","below","beneath","by","d","down","from",
	"in","inside","into","near","off","on","onto","over","out","through","to","toward",
	"u","under","up","upon",None):
		return promptHelp("Command not understood.")
	if Core.player.riding is None:
		for cond in Core.player.conditions():
			if cond.immobile:
				Core.Print(f"You can't jump, you are {cond.name}.")
				return False
	if Core.player.posture() not in ("standing","crouching") or not Core.player.anchor():
		Core.Print("You need to be standing to jump.")
		return False
	if dobj in Data.cardinals:
		return Go(dobj,iobj,prep)

	jumpTo = None
	jumpFrom = Core.player.anchor()
	suffix = ""
	# swap dobj and iobj if using 'from' prep
	if prep == "from":
		return JumpFrom(iobj,dobj,prep)
	if dobj is None: dobj = iobj

	# determine what to jump to, if anything, based on prep and dobj
	if prep in ("d","down","off"):
		if Core.player.anchor() not in (None,Core.player.parent.floor):
			if dobj is not None and not Core.nameMatch(dobj,Core.player.anchor()):
				Core.Print(f"You're not on a '{dobj}'",color="k")
				return False
			jumpTo = Core.player.parent.floor
			suffix = " down"
	elif prep in ("around","by","near","toward","u","up"):
		if dobj is not None:
			jumpTo = findObject(dobj,f"jump near","room")
			if jumpTo is None: return False	
			suffix = f" near {-jumpTo}"
	elif prep == "out" and isinstance(Core.player.parent,Core.Portal):
		jumpTo = Core.player.parent
	elif prep is None and dobj is None:
		jumpTo = Core.player.anchor()
	if jumpTo is None:
		if prep is None: prep = "on"
		jumpTo = findObject(dobj,f"jump {prep}","room")
		if jumpTo is None: return False
		if jumpTo is Core.player.anchor() and jumpTo is not Core.player.parent:
			Core.Print(f"You're already on {-jumpTo}.")
			return False
		suffix = f" {prep} {-jumpTo}"

	# traverse jump target if possible/commanded
	if prep in ("d","down","off") and jumpTo is Core.player.parent.floor:
		return Dismount(dobj,iobj,prep)
	if prep in ("across","d","down","off","over","through"):
		if Core.hasMethod(jumpTo,"traverse"):
			return jumpTo.traverse(Core.player,dir=prep,verb="jump")
		else:
			Core.Print(f"{+jumpTo} can't be traversed.")
			return False
	if prep in ("in","inside","into","on","onto","upon","out"):
		if Core.hasMethod(jumpTo,"traverse") and getattr(jumpTo,"open",True):
			return jumpTo.traverse(Core.player,dir=prep,verb="jump")

	# actually try the jump, with an ATHL contest to determine success
	jumpFromSize = jumpFrom.Size() if jumpFrom else 1
	jumpToSize = jumpTo.Size() if jumpTo else 1
	difficulty = Core.min1(20 - (jumpFromSize // 10) - (jumpToSize // 5))
	if jumpTo is jumpFrom: difficulty //= 2
	else: Core.player.Dismount(posture="crouch",silent=True)
	contest = Core.roll(Core.player.ATHL()) - difficulty
	Core.Print(f"You jump{suffix}!")
	if contest <= 0:
		return Core.player.fall(max(3,abs(contest)//5))

	# do extra position changing
	if prep in ("behind","below","beneath","under"):
		return Hide(dobj,iobj,prep,I=jumpTo,posture="crouch")
	if prep in ("in","inside","into","on","onto","to","upon"):
		if jumpTo not in Core.player.parent:
			if not Core.player.changeLocation(jumpTo.parent):
				return False
		return Mount(dobj,iobj,prep,M=jumpTo,posture="crouch")
	return True


def Kick(dobj,iobj,prep):
	if dobj is None: dobj = iobj
	if dobj is None:
		dobj = getNoun("What will you kick?")
		if dobj in Data.cancels: return False
	return Attack(dobj,"foot","with")


def Kill(dobj,iobj,prep):
	if prep not in ("using","with",None):
		return promptHelp("Command not understood.")

	if dobj in ("me","myself","player","self"):
		if Core.yesno("Are you sure you want to kill yourself?",color="r"):
			Core.player.death()
			return True
		Core.Print("Fwew, that was close!")
		return False
	return Attack(dobj,iobj,prep)


def Lay(dobj,iobj,prep,M=None):
	if prep not in ("at","behind","below","beneath","by","in","inside","into","near",
	"on","onto","under","upon",None):
		return promptHelp("Command not understood.")
	if dobj is None:
		dobj = iobj

	if (dobj,prep,M) == (None,None,None):
		if Core.player.posture() == "laying":
			Core.Print("You are already laying.")
			return False

	if Core.player.anchor() is None:
		prep = "on"
	if prep is not None and dobj is None and M is None:
		dobj = getNoun(f"What will you lay {prep}?")
		if dobj in Data.cancels: return False
	elif prep is None and dobj is not None:
		prep = "on"

	if prep in ("below","beneath","behind","under"):
		return Hide(dobj,iobj,prep,posture="lay")
	elif prep in ("on","onto","upon","in","inside","into"):
		if M is None:
			M = findObject(dobj,f"lay {prep}","room",preferLocalTree=True)
		if M is None: return False
		if M is Core.player.parent: M = Core.player.parent.floor
		Core.game.setPronouns(M)
		return Mount(dobj,iobj,prep,M=M,posture="lay")
	elif prep in ("at","by","near"):
		obj = findObject(dobj,f"lay {prep}","room",preferLocalTree=True)
		if enforceVerbScope(f"lay {prep}",obj): return False
		Core.Print("You are there.")
	Core.player.changePosture("lay")
	return True


def Lick(dobj,iobj,prep):
	if prep not in ("using","with",None):
		return promptHelp("Command not understood.")

	I = findObject(dobj,"lick",preferLocalTree=True)
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("lick",I,permitSelf=True,permitParent=True): return False
	if isinstance(I,Core.Room):
		Core.Print("You can't lick the air.")
		return False

	if Core.hasMethod(I,"lick"):
		return I.lick(Core.player)
	return I.taste(Core.player)


def Light(dobj,iobj,prep):
	Core.Print("lighting")


def Listen(dobj,iobj,prep):
	Core.Print("listening")


def Lock(dobj,iobj,prep):
	if prep not in ("using","with",None):
		return promptHelp("Command not understood.")

	I = findObject(dobj,"lock",preferLocalTree=True)
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("lock",I,permitParent=True): return False

	if not Core.hasMethod(I,"lock"):
		Core.Print(f"{+I} doesn't lock.")
		return False

	K = findObject(iobj,"lock with","player")
	if K is None: return False

	if not isinstance(K,Items.Key):
		Core.Print(f"You can't lock with {-K}.")
		return False
	return I.lock(Core.player,K)


def Look(dobj,iobj,prep):
	if prep not in ("around","at","down","in","inside","into","on","out","through","up",
	None):
		return promptHelp("Command not understood.")
	if prep is None: prep = "at"

	if dobj is None: dobj = iobj
	if dobj is None and prep == "out":
		if isinstance(Core.player.parent,Core.Container):
			container = Core.player.parent
			if getattr(container,"closed",False):
				Core.Print(f"{+container} is closed.")
				return True
			L = container.parent
			Core.game.setPronouns(L)
			L.describe()
			if Core.hasMethod(L,"examine"):
				L.examine(Core.player)
			return True

	if dobj is None and prep not in ("around","down","up"):
		dobj = getNoun(f"What will you look {prep}?")
		if dobj in Data.cancels: return False

	if any(Core.nameMatch(dobj,c) for c in Core.game.celestials) or prep == "up":
		return Core.game.LookUp(dobj)
	elif dobj in ("me","myself",Core.player.name):
		Core.Print(f"You are {Core.player.desc}")
		return True
	elif prep == "down" or dobj in ("ground","floor"):
		L = Core.player.parent.floor
	elif prep == "around" or dobj in ("around","room","here"):
		L = Core.player.parent
	else:
		L = findObject(dobj,"look at")
		if L is None: return False

	Core.game.setPronouns(L)
	L.describe()
	if Core.hasMethod(L,"examine"):
		L.examine(Core.player)
	return True


def Mount(dobj,iobj,prep,M=None,posture=None):
	if posture not in ("stand","crouch","sit","lay",None):
		return promptHelp("Command not understood.")
	if prep not in ("in","into","inside","on","onto","to","up","upon",None):
		return promptHelp("Command not understood.")

	if dobj is None: dobj = iobj
	if M is None:
		M = findObject(dobj,"get on","room",preferLocalTree=True)
	if M is None: return False
	if M is Core.player.parent: M = Core.player.parent.floor
	Core.game.setPronouns(M)
	# done before enforceVerbScope because it would prevent interaction with floor
	if isinstance(M,Core.Room) or M is Core.player.parent.floor:
		if Core.player.anchor() not in (None,Core.player.parent.floor):
			return Dismount(None,None,None,posture=posture)
	if enforceVerbScope("get on",M,permitParent=True):
		return False
	if M in (Core.player.parent.ceiling, Core.player.parent.walls):
		if not Core.player.hasStatus("clingfast"):
			Core.Print(f"You can't get on {-M}.")
			return False

	if Core.hasMethod(M,"ride"):
		# TODO: add alert() here
		if posture is None:
			posture = "crouch" if Core.player.posture() == "crouching" else "sit"

	# if "stand on snake" or something
	if posture in ("stand","crouch"):
		stepOn = isinstance(M,Core.Creature) and M.posture() == "laying"
		stepOn = M.Weight() < Core.player.Weight() // 5 or stepOn
		if stepOn and not M.material().liquid:
			Core.player.changePosture(posture)
			return Attack(dobj,"foot","with",target=M)

	if prep in ("in","into","inside") and prep != M.occupyprep:
		if not Core.hasMethod(M,"traverse"):
			Core.Print(f"{+M} cannot be traversed.")
			return False
		return M.traverse(Core.player,verb=posture,dir=prep)

	if posture is None:
		posture = "stand"
	if isinstance(M,Core.Creature) and Core.player.riding is not M:
		# determine if there is a rider that needs to be pushed off due to lack of space.
		riderToPush = None
		if M.riders() and Core.player.Size() > M.ridingSpace(Core.player):
			riderToPush = M.riders()[0]
		if riderToPush is not None:
			question = f"You would have to push {-riderToPush} off of {-M}. Proceed?"
			if not Core.yesno(question):
				return False
	return Core.player.Mount(M,posture)


def Open(dobj,iobj,prep):
	if prep not in ("using","with",None):
		return promptHelp("Command not understood.")

	I = findObject(dobj,"open",preferLocalTree=True)
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("open",I,permitParent=True): return False

	if Core.hasMethod(I,"open"):
		return I.open(Core.player)
	elif hasattr(I,"locked") and I.locked:
		Core.Print(f"{+I} is locked.")
		return False
	Core.Print(f"{+I} doesn't open.")
	return False


def Play(dobj,iobj,prep):
	Core.Print("playing")


def Point(dobj,iobj,prep):
	Core.Print("pointing")


def Pour(dobj,iobj,prep,I=None):
	if prep not in ("in","into","inside","on","onto","out","upon",None):
		return promptHelp("Command not understood.")

	if I is None: I = findObject(dobj,"pour","player")
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("pour",I,permitParent=False): return False

	if not Core.hasMethod(I,"pour"):
		Core.Print(f"You can't pour {-I}.")
		return False

	R = findObject(iobj,"pour on")
	if R is None: return False

	if prep is None: prep = "on"
	if R is not None: Core.Print(f"You pour {-I} {prep} {-R}.")
	else: Core.Print(f"You pour out {-I}.")
	I.pour(R)
	return True


def Pray(dobj,iobj,prep):
	Core.Print("praying")


def Press(dobj,iobj,prep):
	Core.Print("pressing")


def Pull(dobj,iobj,prep):
	# accomodate "pull the door", "pull the weeds"
	Core.Print("pulling")


def Punch(dobj,iobj,prep):
	if dobj is None:
		dobj = getNoun("What will you punch?")
		if dobj in Data.cancels: return False
	return Attack(dobj,"fist","with")


def Push(dobj,iobj,prep):
	Core.Print("pushing")


def Put(dobj,iobj,prep):
	if prep not in ("in","into","inside","on","onto","upon","down",None):
		return promptHelp("Command not understood.")

	if prep is None:
		prep = "into"

	I = findObject(dobj,"put","player")
	if I is None: return False
	Core.game.setPronouns(I)
	itemPhrase = -I

	# if input was 'put item down'
	if prep == "down" and iobj is None:
		return Drop(dobj,None,prep,I=I)

	if iobj is None:
		iobj = getNoun(f"What will you put {itemPhrase} {prep}?")
		if iobj in Data.cancels: return False
	R = findObject(iobj,f"put {prep}",preferLocalTree=True)
	if R is None: return False
	recipientPhrase = -R
	if enforceVerbScope(f"put {prep}",R): return False
	if R is Core.player.parent or R is Core.player.parent.floor:
		return Drop(dobj,None,None,I=I)

	if isinstance(I,Core.Compass) and Core.player.countCompasses() == 1:
		q = "Are you sure you want to lose your compass? You might get lost!"
		if not Core.yesno(q):
			return False

	if prep in ("in","into","inside"):
		if not isinstance(R,Core.Container):
			Core.Print(f"You can't put {-I} {prep} {-R}.")
			return False
		elif not R.canAdd(I):
			Core.Print(f"You can't put {-I} {prep} {-R}. There's not enough room.")
			return False
		elif getattr(R,"closed",False) and not R.open(Core.player):
			return False
		else:
			removed = Core.player.remove(I)
			assert removed, f"Failed to remove {I} from the player's Inventory"
			if iobj == "here": Core.Print(f"You put {itemPhrase} here.")
			else: Core.Print(f"You put {itemPhrase} in {recipientPhrase}.")
			entered = R.enter(I)
			assert entered, f"Failed to put {I} in {R} after successful admission check"
			# outprep = "on" if isinstance(R,Items.Table) else "in"
			return True

	if isinstance(R,Core.Portal) and "down" in R.links:
		if getattr(R,"closed",False):
			Core.Print(f"{+R} is closed.")
			return False
		if not R.canPass(I):
			Core.Print(f"There's not enough room in {-R} for {-I}.")
			return False
		if I.parent is not R.parent and not R.parent.canAdd(I):
			Core.Print(f"You can't put {-I} {prep} {-R}. There's not enough room.")
			return False
		if isinstance(I,Core.Creature):
			Core.player.removeCarry(I,drop=False)
		else:
			removed = Core.player.remove(I)
			assert removed, f"Failed to remove {I} from the player's Inventory"
			entered = R.parent.enter(I)
			assert entered, f"Failed to move {I} beside {R} after successful admission check"
		return R.transfer(I)

	if R in Core.player:
		Core.Print(f"You can't put anything {prep} {-R},"+R/"is in your Inventory.")
		return False
	elif not Core.hasMethod(R,"occupy"):
		Core.Print(f"You can't put {-I} {prep} {-R}.")
		return False
	elif I not in R.parent and not R.parent.canAdd(I):
		Core.Print(f"You can't put {-I} {prep} {-R}. There's not enough room.")
		return False

	if isinstance(I,Core.Creature) and isinstance(R,Core.Creature):
		riders = R.riders()
		if riders and I.Size() > R.ridingSpace(I):
			Core.Print("There's not enough space. " + \
				(R+f"is occupied by {-riders[0]}."))
			return False

	if I in Core.player.carrying():
		Core.player.removeCarry(I,silent=True,drop=False)
	if I.parent is not R.parent:
		removed = Core.player.remove(I)
		assert removed, f"Failed to remove {I} from the player's Inventory"
		entered = R.parent.enter(I)
		assert entered, f"Failed to move {I} beside {R} after successful admission check"
	if not R.occupy(I,actor=Core.player):
		return False
	if iobj == "here": Core.Print(f"You put {itemPhrase} here.")
	else: Core.Print(f"You put {itemPhrase} on {recipientPhrase}.")
	return True


def Release(dobj,iobj,prep):
	Core.Print("releaseing")


def Restrain(dobj,iobj,prep):
	if prep not in ("using","with",None):
		return promptHelp("Command not understood.")

	C = findObject(dobj,"restrain","room",preferLocalTree=True)
	if C is None: return False
	Core.game.setPronouns(C)
	if enforceVerbScope("restrain",C,permitParent=False): return False

	# TODO: can't restrain creature you're already riding??
	if not isinstance(C,Core.Creature):
		Core.Print(f"You can't restrain {-C}.")
		return False

	I = None
	if iobj is not None:
		I = findObject(iobj,"restrain with","player")
		if I is None: return False
		if not Core.hasMethod(I,"RestrainWith"):
			Core.Print(f"You can't restrain with {-I}.")
			return False

	if C.hasStatus("restrained"):
		Core.Print(f"{-C} is already restrained.")
	Core.Print(f"You try to restrain {-C}",color="o")
	if not C.restrain(Core.player,I):
		return False
	return True


def Return(*args): 
	return Go(None, Core.game.prevroom.name.lower(), None)


def Ring(dobj,iobj,prep):
	Core.Print("ringing")


def Rub(dobj,iobj,prep):
	if prep not in ("using","with",None):
		return promptHelp("Command not understood.")

	I = findObject(dobj,"rub",preferLocalTree=True)
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("rub",I): return False

	if Core.hasMethod(I,"rub"):
		return I.rub(Core.player)
	return Touch(dobj,iobj,prep)


def Save(dobj,iobj,prep,quick=False):
	if quick:
		Menu.quickSave("quicksave")
		Core.waitInput("Quicksaved.",color="k")
	else:
		Menu.saveGame(dobj)
	return False


def Search(dobj,iobj,prep):
	Core.Print("searching")


def Shoot(dobj,iobj,prep):
	Core.Print("shooting")


def Shove(dobj,iobj,prep):
	Core.Print("shoveing")


def Sit(dobj,iobj,prep):
	if prep not in ("at","behind","below","beneath","by","in","inside","into","near",
	"on","onto","under","upon",None):
		return promptHelp("Command not understood.")
	if dobj is None:
		dobj = iobj

	if (dobj,prep) == (None,None):
		if Core.player.posture() == "sitting":
			Core.Print("You are already sitting.")
			return False

	if Core.player.anchor() is None:
		prep = "on"
	if prep is not None and dobj is None:
		dobj = getNoun(f"What will you sit {prep}?")
		if dobj in Data.cancels: return False
	elif prep is None and dobj is not None:
		prep = "on"

	if prep in ("below","beneath","behind","under"):
		return Hide(dobj,iobj,prep,posture="sit")
	elif prep in ("on","onto","upon","in","inside","into"):
		M = findObject(dobj,f"sit {prep}","room",preferLocalTree=True)
		if M is None: return False
		Core.game.setPronouns(M)
		return Mount(dobj,iobj,prep,M=M,posture="sit")
	elif prep in ("at","by","near"):
		obj = findObject(dobj,f"sit {prep}","room",preferLocalTree=True)
		if enforceVerbScope(f"sit {prep}",obj): return False
		Core.Print("You are there.")
	Core.player.changePosture("sit")
	return True


def Sleep(dobj,iobj,prep):
	if prep not in ("behind","below","beneath","in","inside","into","on","onto","over",
	"under","upon","using","with",None):
		return promptHelp("Commmand not understood")

	for condition in Core.player.conditions():
		if condition.damage is not None:
			Core.Print(f"This is no time for slumber! You are {condition.name}.",
			color="o")
			return False

	if prep is None: prep = "on"
	if dobj is None: dobj = iobj

	if dobj is not None:
		I = findObject(dobj,f"sleep {prep}","room",preferLocalTree=True)
		if I is None and not Core.yesno("Would you like to sleep on the ground?"):
			return False
	else:
		I = Core.player.anchor()
		if I is Core.player.parent.floor and Core.player.parent.floor is not None:
			if not Core.yesno("Would you like to sleep on the ground?"):
				return False

	if not Core.player.hasStatus("laying"):
		Lay(dobj,iobj,"on",M=I)
	if not Core.player.hasStatus("laying"):
		Core.Print("You can't sleep, you're not laying down.")
		return False

	if not Core.player.hasStatus("cozy"):
		Core.waitInput("Your sleep will not be very restful...")

	sleeptime = 90 + randint(1,20)
	if Core.player.hasStatus("weariness"):
		sleeptime *= 2
	Core.player.addStatus("asleep",dur=sleeptime)
	Core.ellipsis(sleeptime//Core.game.hourlength)
	Core.game.silent=True
	return True


def Smell(dobj,iobj,prep):	
	if prep not in ("from","in","inside","into","using","with",None):
		return promptHelp("Command not understood.")
	# 'smell in the chest' smells the chest
	if dobj is None:
		dobj = iobj
		iobj = None

	# TODO: if blinded, randomly smell something in the room?
	if dobj in ("here","room"):
		I = Core.player.parent.floor
	else:
		# 'smell the goblin from the chest': the goblin must be in the chest
		if iobj is not None and prep in ("from","in","inside","into"):
			I = findObject(dobj,"smell",reqSource=iobj,preferLocalTree=True)
		else:
			I = findObject(dobj,"smell",preferLocalTree=True)
	if I is None: return False
	# a vessel or closed container answers for its contents when smelled
	if I.parent is not None and I.parent is not Core.player.parent and \
	(Core.hasMethod(I.parent,"imbibe") or getattr(I.parent,"closed",False)):
		I = I.parent
	Core.game.setPronouns(I)
	if enforceVerbScope("smell",I,permitSelf=True,permitParent=True): return False

	if I is None:
		Core.Print("You smell nothing.")
		return True
	return I.smell(Core.player)


def Spur(dobj,iobj,prep):
	if prep not in ("at","on","to","upon",None):
		return promptHelp("Command not understood.")
	if dobj is None:
		dobj = getNoun("What will you spur?")
		if dobj in Data.cancels: return False
	M = findObject(dobj,"spur","room",preferLocalTree=True)
	if M is None: return False
	Core.game.setPronouns(M)
	if enforceVerbScope("spur",M): return False

	if M is not Core.player.riding:
		Core.Print(f"You are not riding {-M}.")
		return False
	if not isinstance(M,Core.Creature):
		Core.Print(f"You can't spur {-M}.")
		return False
	Core.Print(f"You spur {-M}.")
	if M.isFriendly():
		M.changePosture("stand")
	return True


def Stand(dobj,iobj,prep):
	if prep not in ("at","behind","below","beneath","by","in","inside","into","near",
	"on","onto","upon",None):
		return promptHelp("Command not understood.")
	if dobj is None:
		dobj = iobj

	if (dobj,prep) == (None,None):
		if Core.player.posture() == "standing":
			Core.Print("You are already standing.")
			return False

	if Core.player.anchor() is None:
		prep = "on"
	if prep is not None and dobj is None:
		dobj = getNoun(f"What will you stand {prep}?")
		if dobj in Data.cancels: return False
	elif prep is None and dobj is not None:
		prep = "on"

	if prep in ("below","beneath","behind","under"):
		return Hide(dobj,iobj,prep,posture="stand")
	elif prep in ("on","onto","upon","in","inside","into"):
		M = findObject(dobj,f"stand {prep}","room",preferLocalTree=True)
		if M is None: return False
		Core.game.setPronouns(M)
		return Mount(dobj,iobj,prep,M=M,posture="stand")
	elif prep in ("at","by","near"):
		obj = findObject(dobj,f"stand {prep}","room",preferLocalTree=True)
		if enforceVerbScope("stand near",obj): return False
		Core.Print("You are there.")
	return Core.player.changePosture("stand")


def Steal(dobj,iobj,prep,I=None):
	# TODO make sure to account for tethers
	Core.Print(f"stealing {dobj} {prep} {iobj}")


def Struggle(dobj,iobj,prep):
	Core.Print("struggleing")


def Swim(dobj,iobj,prep):
	goPreps = ("above","behind","below","beneath","by","into","near","out","to",
	"toward","under")
	swimPreps = ("across","d","down","in","inside","on","onto","over",
	"through","u","up","upon")
	swimmer = Core.player.riding if Core.player.riding else Core.player

	if swimmer.hasStatus("waterwalking") and swimmer.immersed is None:
		Core.Print(swimmer+"can't swim while waterwalking.")
		return False
	if (dobj,iobj,prep) == (None,None,None):
		if swimmer.immersed is None:
			dobj = getNoun("What will you swim in?")
		if dobj in Data.cancels:
			return False

	if dobj in Data.directions: dobj = Data.directions[dobj]
	if prep in goPreps or (dobj is None and prep in ("u","up","d","down")) or \
	((dobj in Data.directions.values() or dobj in Core.player.parent.allDirs()) and \
	prep not in swimPreps):
		if swimmer.immersed is None:
			Core.Print(("You are" if swimmer is Core.player else +swimmer+" is") + \
				" not swimming in anything.")
			return False
		if swimmer.anchor() is not None and \
		not swimmer.immersed.canSubmerge(swimmer):
			Core.Print(f"{+swimmer.immersed} is too shallow to swim in.")
			return False
		if not swimmer.canSwim():
			Core.Print("You can't swim!" if swimmer is Core.player else \
				f"{+swimmer} can't swim!")
			return False
		if dobj is not None:
			return Go(dobj,iobj,prep)
		if isinstance(Core.player.parent,Core.Room) and \
		Core.player.parent.material().liquid:
			return Go(dobj,iobj,prep)
		if prep in ("above","out","up") and \
		swimmer.hasStatus("submerged"):
			return Core.player.Emerge()
		elif prep in ("below","beneath","d","down","under") and \
		not swimmer.hasStatus("submerged"):
			return Core.player.Submerge()
		return Go(dobj,iobj,prep)

	if prep not in goPreps and prep not in swimPreps and prep is not None:
		return promptHelp("Command not understood.")
	verbprep = "in" if prep is None else prep

	if dobj is None: dobj = iobj
	if dobj == "here":
		dobj = getNoun(f"What will you swim {verbprep} here?")
	S = findObject(dobj,f"swim {verbprep}","room",preferLocalTree=True)
	if S is None: return False
	Core.game.setPronouns(S)
	if enforceVerbScope(f"swim {verbprep}",S,permitParent=True): return False

	Core.player.Dismount(silent=True)
	# TODO: handle 'swim out of here' in a normal room
	if S.material().liquid or prep in ("in","inside","through"):
		if S.material().liquid and Core.player.anchor() is not None and \
		not S.canSubmerge(Core.player):
			Core.Print(f"{+S} is too shallow to swim in.")
			return False
		if Core.player in S:
			Core.Print(f"You are already swimming in {-S}.")
			return False
		if Core.hasMethod(S,"traverse"):
			return S.traverse(Core.player,dir=prep,verb="swim")
	Core.Print(f"You can't swim in {-S}.")
	return False


# if an item is a container, take each of its contents before taking it
def TakeAllRecur(objToTake):
	if objToTake is Core.player:
		return False
	takenAny = False
	if hasattr(objToTake,"contents") and not getattr(objToTake,"closed",False):
		contents = sorted(objToTake.contents())
		for content in contents:
			takenAny = TakeAllRecur(content) or takenAny

	if getattr(objToTake,"fixed",False):
		return takenAny
	if enforceVerbScope("take",objToTake,permitParent=False,permitAnchor=False,
	permitOutside=True):
		return False
	return Core.player.ObtainItem(objToTake) or takenAny


def TakeAll(takeFrom):
	if takeFrom is None: return False
	occupants = takeFrom.occupants() if Core.hasMethod(takeFrom,"occupants") else []
	items = getattr(takeFrom,"items",[])
	if len(occupants) == 0 and len(items) == 0:
		Core.Print(f"{+takeFrom} doesn't have anything to take.")
		return False
	takenAny = False
	# take occupants from atop takeFrom
	for obj in sorted(occupants):
		takenAny = TakeAllRecur(obj) or takenAny
	# if there's items to take from within closed takeFrom, try to open it first
	if len(items) > 0:
		if getattr(takeFrom,"closed",False):
			Core.Print(f"{+takeFrom} is closed.")
			return False
	# take items from within takeFrom
	for obj in sorted(items):
		takenAny = TakeAllRecur(obj) or takenAny
	return takenAny


def Take(dobj,iobj,prep):
	if prep in ("behind","below","beneath","under"):
		return Hide(dobj,iobj,prep)
	if prep not in ("from","in","inside","off","out","up",None):
		return promptHelp("Command not understood.")

	if dobj is None:
		dobj = getNoun("What will you take?")
		if dobj in Data.cancels: return False

	if dobj in ("all","each","everything","it all","them"):
		# TODO: account for 'take everything from ground', so only take uncontained items
		if iobj is None:
			takeFrom = Core.player.parent
		else:
			takeFrom = findObject(iobj,"take from",preferLocalTree=True)
		return TakeAll(takeFrom)

	if iobj in ("here","room",None):
		objToTake = findObject(dobj,"take","room",preferLocalTree=True)
	else:
		objToTake = findObject(dobj,"take",reqSource=iobj,preferLocalTree=True)
	if objToTake is None:
		return False
	Core.game.setPronouns(objToTake)
	if enforceVerbScope("take",objToTake,permitAnchor=False,permitOutside=True):
		return False
	if objToTake.parent is Core.player:
		Core.Print(f"You can't take from your own Inventory.")
		return False
	if objToTake.fixed:
		Core.Print(f"You can't take {-objToTake}.")
		return False
	if isinstance(objToTake,Core.Creature):
		return CarryCreature(objToTake)

	# if it is in a non-player inventory, it will have to be stolen
	if any(isinstance(anc,Core.Creature) for anc in objToTake.ancestors()) and \
	objToTake not in Core.player.objTree():
		return Steal(dobj,iobj,prep,I=objToTake)

	return Core.player.ObtainItem(objToTake)


def Talk(dobj,iobj,prep):
	if prep not in ("at","into","to","toward","with",None):
		return promptHelp("Command not understood.")

	if dobj is None: dobj = iobj
	if dobj is None:
		dobj = getNoun("Who do you want to talk to?")
		if dobj in Data.cancels: return False

	target = findObject(dobj,"talk to","room")
	if target is None: 
		return False
	Core.game.setPronouns(target)

	if not Core.hasMethod(target,"converse"):
		Core.Print(f"There is no response...")
		return False

	target.converse(Core.player)
	return True


def Throw(dobj,iobj,prep,maxspeed=None):
	if prep not in ("at","down","in","into","off","on","onto","out","through","to",
	"toward","up",None):
		return promptHelp("Command not understood.")
	if prep in ("to","toward"):
		maxspeed = 0
	verb = "toss" if maxspeed == 0 else "throw"

	if prep is None:
		prep = "at"
	if prep in ("down","up","in","out"):
		if iobj is None:
			iobj = prep
		prep = None

	I = findObject(dobj,"throw","player")
	if I is None: return False
	if isinstance(I,Core.Compass) and Core.player.countCompasses() == 1:
		q = "Are you sure you want to lose your compass? You might get lost!"
		if not Core.yesno(q):
			return False

	if iobj is None:
		iobj = getNoun(f"What will you {verb} {prep}?")
		if iobj in Data.cancels: return False
	dir = None
	if Core.player.parent.getDirPortalPair(iobj)[0]:
		dir, T = Core.player.parent.getDirPortalPair(iobj)
	elif iobj == "up":
		T = Core.player.parent.ceiling
		dir = "up"
	elif iobj.lower() in Core.player.parent.links.keys():
		T = Core.player.parent.getNewLocation(iobj)
		dir = iobj
	elif iobj == "down":
		T = Core.player.parent.floor
		dir = "down"
	else:
		T = findObject(iobj,f"{verb} {prep}","room")
		if T is None: return False
		dirprep = getattr(T,"passprep","toward")
		dir = f"{dirprep} {-T}"
	if not getattr(T,"open",True): 
		dir = f"at {-T}"
	if T is None:
		T = Core.player.parent
	if T is I:
		Core.Print(f"You can't {verb} {-I} at {I.reflexive()}.",color="k")
		return False
	if dir is None:
		if T is Core.player.parent or T is Core.player.parent.walls:
			dir = "forward"
		elif T is Core.player.parent.floor or T is Core.player.anchor():
			dir = "down"
		elif T is Core.player.parent.ceiling:
			dir = "up"

	if not Core.player.parent.canAdd(I) and I not in Core.player.parent.contents():
		Core.Print(f"You can't {verb} {-I}. There's not enough room.",color="k")
		return False

	Core.player.equipInHand(I,slot="left")
	Core.game.setPronouns(I)
	Core.Print(f"You {verb} {-I} {dir}.")
	Core.player.Throw(I,T,maxspeed=maxspeed)
	return True


# throw at a tree, window, goblin, pit
# throw a rock, sword, black potion, bird, goblin
# toss into a basket? like basketball?


def Tie(dobj,iobj,prep):
	Core.Print("tieing")


def Toss(dobj,iobj,prep):
	return Throw(dobj,iobj,prep,maxspeed=0)


def Touch(dobj,iobj,prep):
	if prep not in ("using","with",None):
		return promptHelp("Command not understood.")

	I = findObject(dobj,"touch",preferLocalTree=True)
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("touch",I,permitParent=True,permitSelf=True): return False

	if Core.hasMethod(I,"touch"):
		return I.touch(Core.player)

	Core.Print(I.Texture())
	return True


def Trip(dobj,iobj,prep):
	Core.Print("triping")


def Try(dobj,iobj,prep):
	Core.Print("Do or do not. There is no try.")
	return False


def Unequip(dobj,iobj,prep):
	if prep is not None:
		return promptHelp("Command not understood.")

	if dobj is None:
		dobj = getNoun("What would you like to unequip?")
		if dobj in Data.cancels: return False

	slot, I = Core.player.inGear(dobj)
	if I is None:
		Core.Print(f"You do not have a '{dobj}' equipped.",color="k")
		return False
	Core.game.setPronouns(I)
	Core.player.unequip(slot)
	return True


def Unlock(dobj,iobj,prep):
	if prep not in ("using","with",None):
		return promptHelp("Command not understood.")

	I = findObject(dobj,"unlock",preferLocalTree=True)
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("unlock",I,permitParent=True): return False

	if not Core.hasMethod(I,"unlock"):
		Core.Print(f"{+I} doesn't unlock.")
		return False
	K = findObject(iobj,"unlock with","player")
	if K is None: return False

	if not isinstance(K,Items.Key):
		Core.Print(f"You can't unlock with {-K}.")
		return False
	return I.unlock(Core.player,K)


def Untie(dobj,iobj,prep):
	Core.Print("untieing")


def Use(dobj,iobj,prep):
	I = findObject(dobj,"use",preferLocalTree=True)
	if I is None: return False
	Core.game.setPronouns(I)
	if enforceVerbScope("use",I,permitParent=True): return False

	if not Core.hasMethod(I,"use"):
		Core.Print(f"You can't use {-I}.")
		return False
	return I.use(Core.player)


def Wait(dobj,iobj,prep):
	Core.waitInput("You wait...")
	Core.Print()
	return True


def Wave(dobj,iobj,prep):
	Core.Print("waveing")




##################################
## ACTION FUNCTION DICTIONARIES ##
##################################


cheatcodes = {
	"\\chk":Check,
	"\\dgn":Diagnostic,
	"\\evl":Evaluate,
	"\\exe":Execute,
	"\\get":Get,
	"\\grw":Grow,
	"\\ing":Honor,
	"\\lrn":Learn,
	"\\lob":Lob,
	"\\mbu":Imbue,
	"\\mod":Mode,
	"\\pot":Pypot,
	"\\set":Set,
	"\\shk":Shrink,
	"\\spn":Spawn,
	"\\tst":Test,
	"\\tpt":Teleport,
	"\\wrp":Warp,
	"\\xpl":Expell,
	"\\zap":Zap,
	"\x02":Honor,  # Ctrl-B ☻
	"\x04":lambda _: None, # Ctrl-D ♦ (reserved for future use)
	"\x05":lambda _: Zap(["","all"]),  # Ctrl-E ♣
	"\x10":lambda _: Learn(["",100]), # Ctrl-P ►
	"\x11":lambda _: Fortify([""]), # Ctrl-Q ◄
	"\x12":lambda _: None,  # Ctrl-R ↕ (reserved for future use)
	"\x13":lambda _: Save(None,None,None,quick=True),  # Ctrl-S ‼
	"\x14": lambda _: None,  # Ctrl-T ¶ (reserved for future use) 
	"\x15":lambda _: Pypot(["",1000]),  # Ctrl-U §
	"\x17":lambda _: Imbue(["","flying"]), # Ctrl-W ↨
	"\x18":Grow, # Ctrl-X ↑
	"\x19":Shrink, # Ctrl-Y ↓
}

# contains corresponding functions for all items in Data.shortverbs or stat commands
statcommands = {
"abilities":Core.Player.printAbility,
"back":Return,
"back up":Return,
"carrying":Core.Player.printCarrying,
"commands":Commands,
"cough":Cough,
"examples":Examples,
"exits":Exits,
"gear":Core.Player.printGear,
"help":Menu.gameInfo,
"here":Core.game.currentroom.describe,
"hp":Core.Player.printHP,
"info": Menu.gameInfo,
"information": Menu.gameInfo,
"inv":Core.Player.printInv,
"inventory":Core.Player.printInv,
"level":Core.Player.printLV,
"ligma":lambda _: Core.Print("Ligma balls!"),
"lv":Core.Player.printLV,
"money":Core.Player.printMoney,
"mp":Core.Player.printMP,
"pos":Core.Player.printPosition,
"position":Core.Player.printPosition,
"riding":Core.Player.printRiding,
"rp":Core.Player.printRP,
"size":lambda _: Core.Print("Size:",Core.player.Size()),
"smile":Smile,
"spells":Core.Player.printSpells,
"stats":Core.Player.openDisplay,
"status":Core.Player.printStatus,
"time":Time,
"traits":Core.Player.printTraits,
"verbs":Commands,
"weapons":Core.Player.printWeapons,
"where":Where,
"weight":lambda _: Core.Print("Weight:",Core.player.Weight()),
"wink":Wink,
"xp":Core.Player.printXP,
"yawn":Yawn,
":)": Smile,
":(": Cry,
":d": Laugh,
":p": Sing,
";)": Wink,
":o": Shout,
}

shortcommands = (list(statcommands.keys()) +
					list(Data.colors.keys()) +
					list(Data.shortactions) +
					list(Data.traits) +
					list(Data.abilities) +
					list(Data.hellos) +
					list(Data.goodbyes) +
					list(Data.laughs)
				)

actions = {
"attack":Attack,
"bite":Bite,
"break":Break,
"build":Craft,
"caress":Caress,
"carry":Take,
"cast":Cast,
"catch":Catch,
"climb":Climb,
"close":Close,
"craft":Craft,
"crawl":Crouch,
"create":Craft,
"cross":Cross,
"crouch":Crouch,
"cut":Cut,
"cry":Cry,
"dance":Dance,
"define":Define,
"describe":Describe,
"dismount":Dismount,
"dive":Dive,
"do":Do,
"dodge":Dodge,
"doff":Doff,
"don":Don,
"drink":Drink,
"drive":Spur,
"drop":Drop,
"duck":Crouch,
"dump":Dump,
"dump out":Dump,
"eat":Eat,
"empty":Dump,
"enter":Enter,
"equip":Equip,
"escape":Escape,
"examine":Look,
"exit":Exit,
"fall asleep":Sleep,
"feed":Feed,
"feel":Touch,
"fight":Attack,
"fill":Fill,
"find":Find,
"fish":Fish,
"float":Fly,
"fly":Fly,
"follow":Follow,
"fuck":Fuck,
"get":Take,
"get in":Enter,
"get into":Enter,
"get inside":Enter,
"get down":Dismount,
"get off":Exit,
"get on":Mount,
"get out":Exit,
"get up":Dismount,
"give":Give,
"go":Go,
"go to sleep":Sleep,
"grab":Take,
"grapple":Take,
"hand":Give,
"have sex":Fuck,
"head":Go,
"hear":Listen,
"hide":Hide,
"hit":Attack,
"ignite":Ignite,
"insert":Insert,
"jump":Jump,
"jump down from":JumpFrom,
"jump from":JumpFrom,
"jump to":Jump,
"jump up":Jump,
"kick":Kick,
"kill":Kill,
"laugh":Laugh,
"lay":Lay,
"lay down":Lay,
"leap": Jump,
"leave":Exit,
"let go": Drop,
"lick":Lick,
"lie down":Lay,
"light":Ignite,
"listen":Listen,
"lock":Lock,
"look":Look,
"lounge":Lay,
"make":Craft,
"make love":Fuck,
"mount":Mount,
"move":Go,
"nap":Sleep,
"obtain":Take,
"offer":Give,
"open":Open,
"pet":Caress,
"pick":Take,
"pick up":Take,
"place":Put,
"play":Play,
"point":Point,
"pour":Pour,
"pour out":Pour,
"pray":Pray,
"press":Press,
"proceed":Go,
"pull":Pull,
"punch":Punch,
"push":Push,
"put":Put,
"put away":Unequip,
"put down":Drop,
"put on":Don,
"quaff":Drink,
"quit":Quit,
"read":Look,
"release":Release,
"remove":Unequip,
"rest":Sleep,
"restrain":Restrain,
"return":Return,
"ride":Mount,
"ring":Ring,
"rub":Rub,
"run":Go,
"save":Save,
"scream":Shout,
"search":Search,
"set":Put,
"set down":Drop,
"shoot":Shoot,
"shout":Shout,
"shove":Shove,
"shut":Close,
"sit":Sit,
"sit down":Sit,
"sit up":Sit,
"sing":Sing,
"slap":Punch,
"sleep":Sleep,
"slice":Cut,
"slumber":Sleep,
"smash":Break,
"smell":Smell,
"sneak":Crouch,
"sniff":Smell,
"snooze":Sleep,
"speak":Talk,
"spur":Spur,
"squat":Crouch,
"stand":Stand,
"stand up":Stand,
"steal":Steal,
"step":Stand,
"stomp":Kick,
"stow":Unequip,
"strike":Attack,
"stroke":Caress,
"struggle":Struggle,
"submerge": Dive,
"swim":Swim,
"take":Take,
"take a bite":Bite,
"take a drink":Drink,
# "take a dump":Poop,
# "take a leak":Pee,
"take a nap":Sleep,
# "take a piss":Pee,
"take a seat":Sit,
# "take a shit":Poop,
"take a sip":Lick,
"take a smell":Smell,
"take a sniff":Smell,
"take a step":Go,
"take a swim":Swim,
"take a walk":Go,
"take cover":Hide,
"take off":Doff,
"talk":Talk,
"taste":Lick,
"throw":Throw,
"tie":Tie,
"tinker":Craft,
"toss":Toss,
"touch":Touch,
"travel":Go,
"trip":Trip,
"try":Try,
"unequip":Unequip,
"unlock":Unlock,
"untie":Untie,
"use":Use,
"view":Look,
"wade":Go,
"wait":Wait,
"walk":Go,
"wave":Wave,
"wear":Don,
"yell":Shout
}


# headbutt
# poke
# remove clothing/strip
# show/reveal
# think
# write
# draw/sheath/stow
# bow
# slap
# vomit?
# sniff
# grunt/moan/groan/roar/rawr/argh/snarl
# squirm -> struggle
# dive/jump/leap (dive deeper?)
# untie
# whip (attack)
# activate/turn [on]
# deactivate/turn [off]
# dress/undress/strip
# hold -> take and equip? or assert in inv already?
# spit
# snatch
# approach (redirect to go or talk)
# ponder (the orb, to see future?)
# douse,drench -> reverse of pour on?
# converse/communicate/discuss
# say hello -> hello
# run away -> flee/escape
# sprint/run
# flick/tap
# knock/bang
# knock over/tip over/flip over/overturn, topple, pour?
	# related to shove/push?
# sip -> drink or lick?
# insert (key) -> unlock
# lift -> carry
# mix/stir -> brew?
# greet -> wave or talk?
# scratch/itch
# switch/turn on/off,toggle
# stop (stop him, stop hiding, stop riding, stop running, etc)
# smoke
# weave/sew
# guard/shield/block/protect/cover
# meditate
# evade -> dodge
# stare/gaze -> look
# fart, burp
# pick -> a lock or a berry
# step on
# kiss/smooch
# giggle
# shake? (shake hands?)
# browse/peruse -> look
# roll (in the mud?)
# pilfer -> steal
# swing (an item)
# crush/squash
# ligma/sugma
# buy/pay/purchase, sell, trade
# embrace/hug
# stab/slash
# shave?
# swallow
# fly/float/hover? (rename the spell, or if already flying, just redirect to go)
# pierce
# hump -> fuck
# curse/swear
# pee/poop/piss/shit on (soil your pants if they have them on)
# choke/strangle
# paint/draw
# carve/whittle/hew
# chase -> follow?
# drive -> ride
# feed (food) -> give
# scale -> climb
# water,splash -> pour on
# dig, bury
# rip, tear -> break
# nudge -> spur or shove?
# reload?
# reel -> fish?
# cook/brew
# clean/sweep/mop/wipe?
# lay -> lay? (make own command?)
# chop -> slash -> attack
# hop -> jump
# chew -> eat
# strike -> ignite/hit
# lift -> carry
# kneel -> crouch
# lasso
# ask/inquire -> talk
# snuff/put out/blow out
# investigate -> examine -> look??
# flip/backflip??
# row/steer (if not mounted -> ride, else -> go)
# stop
# blow/breath
# clap
# snap
# observe/watch
# capture (with a net?) -> take?
# loot/scavenge/forage/salvage/harvest/pluck