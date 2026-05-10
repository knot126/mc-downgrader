#!/usr/bin/env python3
"""
Knot's MC 26.1.x world downgrader
"""

import nbt
from nbt import (
	Byte, Short, Int, Long, Double, Float, List, String, Compound, IntArray,
	LongArray
)

from os import remove, rename, chdir, getcwd, listdir, walk
from os.path import join, exists
from shutil import rmtree, move, copytree
from pathlib import Path
from struct import pack

import binascii

from argparse import ArgumentParser

def opt_rename(src, dst):
	try:
		rename(src, dst)
	except:
		pass

def fixup_data_hier(data_dir):
	# Flatten file hierarchy
	for root, dirs, files in walk(data_dir):
		for file in files:
			if file == 'last_id.dat':
				# Undo rename of idcount.dat
				rename(join(root, file), join(data_dir, 'idcounts.dat'))
			# elif str(Path(root).parent) == 'minecraft' and Path(root).stem == 'maps':
			elif "maps" in root:
				# Fix map data storage
				rename(join(root, file), join(data_dir, f'map_{file}'))
			elif file == 'command_storage.dat':
				# Fix command storage namespace format
				rename(join(root, file), join(data_dir, f'command_storage_{root}.dat'))
			else:
				rename(join(root, file), join(data_dir, file))
	
	# Restore original chunks.dat name
	if exists(join(data_dir, 'chunk_tickets.dat')):
		rename(join(data_dir, 'chunk_tickets.dat'), join(data_dir, 'chunks.dat'))
	
	# Delete namespaced folders
	for root, dirs, files in walk(data_dir):
		for dir in dirs:
			rmtree(join(root, dir))

args = ArgumentParser(prog="MC Downgrader", description="Try to downgrade MC 26.1 worlds to MC 1.21.11", epilog="Warning: World will be modified in-place. Make a copy of the world before using this tool or you will cry!")
args.add_argument('world', help="Path to world folder")
args.add_argument('-m', '--move-files', help="Only move files; don't update level.dat", action="store_true")
args.add_argument('-l', '--level-merge', help="Only merge level.dat; don't move files", action="store_true")
args = args.parse_args()

WORLD_DIR = args.world
OLD_CWD = getcwd()

# Switch to world dir
chdir(WORLD_DIR)

def file_moves():
	# Basic stuff like renames and re-locations
	print("Moving Overworld")
	if exists('dimensions/minecraft/overworld'):
		copytree('dimensions/minecraft/overworld', '.', dirs_exist_ok=True)
	print("Moving Nether")
	if exists('dimensions/minecraft/the_nether'):
		move('dimensions/minecraft/the_nether', 'DIM-1')
	print("Moving The End")
	if exists('dimensions/minecraft/the_end'):
		move('dimensions/minecraft/the_end', 'DIM1')
	print("Deleteing old Overworld files")
	if exists('dimensions/minecraft/overworld'):
		rmtree('dimensions/minecraft/overworld')

	# Data directories
	print("Fixing main data directory")
	fixup_data_hier('data')
	print("Fixing Nether data directory")
	fixup_data_hier('DIM-1/data')
	print("Fixing The End data directory")
	fixup_data_hier('DIM1/data')

	print("Fixing raids in The End")
	opt_rename('DIM1/data/raids.dat', 'DIM1/data/raids_end.dat')

	# Player data
	print("Fixing player data directories")
	try:
		move('players/advancements', 'advancements')
		move('players/data', 'playerdata')
		move('players/stats', 'stats')
		rmtree('players')
	except:
		print("Failed: Aussming that player data already moved")
	
	# Resource packs
	print("Moving world resource pack")
	opt_rename('resourcepacks/resources.zip', 'resources.zip')
	
	try:
		for namespace in listdir('generated'):
			opt_rename(f'generated/{namespace}/structures', f'generated/{namespace}/structure')
	except:
		pass

# level.dat re-merge
DIFFICULTY_MAP = {"peaceful": 0, "easy": 1, "normal": 2, "hard": 3}

def ints_to_uuid(ints):
	uuid = "".join([str(binascii.hexlify(pack(">i", ints[i])), 'utf-8') for i in range(4)])
	return f'{uuid[0:8]}-{uuid[8:12]}-{uuid[12:16]}-{uuid[16:20]}-{uuid[20:32]}'

def level_dat_remerge():
	print("Re-merging level.dat")
	
	level_dat_root_name, level_dat = nbt.load_file('level.dat')
	level = level_dat['Data']
	
	# Singleplayer player
	print("Merging singleplayer profile")
	if 'singleplayer_uuid' in level:
		player = nbt.load_file("playerdata/" + ints_to_uuid(level['singleplayer_uuid']) + ".dat")[1]
		level['Player'] = player
		del level['singleplayer_uuid']
	
	# Difficulty fix
	print("Updating difficulty options")
	level['Difficulty'] = Int(DIFFICULTY_MAP[level['difficulty_settings']['difficulty']])
	level['DifficultyLocked'] = level['difficulty_settings']['locked']
	level['hardcore'] = level['difficulty_settings']['hardcore']
	del level['difficulty_settings']
	
	# Migrate weather data
	print("Merging weather.dat")
	weather = nbt.load_file("data/weather.dat")[1]['data']
	level.merge(weather)
	level.rename('clear_weather_time', 'clearWeatherTime')
	level.rename('rain_time', 'rainTime')
	level.rename('thunder_time', 'tunderTime')
	
	# Wandering trader data
	print("Merging wandering_trader.dat")
	trader = nbt.load_file("data/wandering_trader.dat")[1]['data']
	level.merge(trader)
	level.rename('spawn_chance', 'WanderingTraderSpawnChance')
	level.rename('spawn_delay', 'WanderingTraderSpawnDelay')
	
	# Ender dragon fight
	print("Merging ender_dragon_fight.dat")
	dragon = nbt.load_file("DIM1/data/ender_dragon_fight.dat")[1]['data']
	level["DimensionData"] = Compound()
	level["DimensionData"]["1"] = Compound()
	level["DimensionData"]["1"]["DragonFight"] = dragon
	dragon.rename('exit_portal_location', 'ExitPortalLocation')
	dragon.rename('gateways', 'Gateways')
	dragon.rename('dragon_uuid', 'Dragon')
	dragon.rename('dragon_killed', 'DragonKilled')
	dragon.rename('previously_killed', 'PreviouslyKilled')
	dragon.rename('needs_state_scanning', 'NeedsStateScanning')
	
	# Scheduled events
	print("Merging scheduled_events.dat")
	events = nbt.load_file("data/scheduled_events.dat")[1]['data']['events']
	level["ScheduledEvents"] = events
	
	for event in events:
		event.rename('id', 'Name')
		event.rename('trigger_time', "TriggerTime")
		event.rename('callback', 'Callback')
		event.rename('type', 'Type')
	
	# World gen settings
	print("Merging world_gen_settings.dat")
	worldgen = nbt.load_file("data/world_gen_settings.dat")[1]['data']
	level["WorldGenSettings"] = worldgen
	worldgen.rename('generate_structures', 'generate_features')
	
	def generic_merge(filename, element):
		print(f"Merging {filename}")
		obj = nbt.load_file(f"data/{filename}")[1]['data']
		level[element] = obj
	
	generic_merge("custom_boss_events.dat", "CustomBossEvents")
	generic_merge("game_rules.dat", "game_rules")
	generic_merge("world_clocks.dat", "world_clocks")
	
	# remove("data/weather.dat")
	# remove("data/wandering_trader.dat")
	# remove("DIM1/data/ender_dragon_fight.dat")
	# remove("data/scheduled_events.dat")
	# remove("data/world_gen_settings.dat")
	
	rename('level.dat', 'level_26.dat')
	nbt.dump_file('level.dat', level_dat, level_dat_root_name)

no_options = not args.move_files and not args.level_merge
should_move_files = no_options or args.move_files
merge_level_dat = no_options or args.level_merge

if should_move_files: file_moves()
if merge_level_dat: level_dat_remerge()

# Move back to old dir
chdir(OLD_CWD)
