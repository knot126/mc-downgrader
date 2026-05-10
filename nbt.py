#!/usr/bin/env python3
"""
Utility for working with Minecraft's NBT format
"""

import gzip
import struct

from io import BytesIO
from pathlib import Path

pack = lambda fmt, data: struct.pack(f">{fmt}", data)
unpack = lambda fmt, data: struct.unpack(f">{fmt}", data)[0]


class End:
	"Represents the end of a compound tag, possibly appears in empty lists."
	type_id = b'\x00'
	
	def __repr__(self):
		return "End()"

class Byte(int):
	"8-bit signed integer"
	type_id = b'\x01'
	
	@classmethod
	def read_payload(self, f):
		return self(unpack('b', f.read(1)))
	
	def write_payload(self, f):
		f.write(pack('b', self))
	
	def __repr__(self):
		return f"Byte({super().__repr__()})"

class Short(int):
	"16-bit signed integer"
	type_id = b'\x02'
	
	@classmethod
	def read_payload(self, f):
		return self(unpack('h', f.read(2)))
	
	def write_payload(self, f):
		f.write(pack('h', self))
	
	def __repr__(self):
		return f"Short({super().__repr__()})"

class Int(int):
	"32-bit signed integer"
	type_id = b'\x03'
	
	@classmethod
	def read_payload(self, f):
		return self(unpack('i', f.read(4)))
	
	def write_payload(self, f):
		f.write(pack('i', self))
	
	def __repr__(self):
		return f"Int({super().__repr__()})"

class Long(int):
	"64-bit signed integer"
	type_id = b'\x04'
	
	@classmethod
	def read_payload(self, f):
		return self(unpack('q', f.read(8)))
	
	def write_payload(self, f):
		f.write(pack('q', self))
	
	def __repr__(self):
		return f"Long({super().__repr__()})"

class Float(float):
	"32-bit IEEE754 float"
	type_id = b'\x05'
	
	@classmethod
	def read_payload(self, f):
		return self(unpack('f', f.read(4)))
	
	def write_payload(self, f):
		f.write(pack('f', self))
	
	def __repr__(self):
		return f"Float({super().__repr__()})"

class Double(float):
	"64-bit IEEE754 float"
	type_id = b'\x06'
	
	@classmethod
	def read_payload(self, f):
		return self(unpack('d', f.read(8)))
	
	def write_payload(self, f):
		f.write(pack('d', self))
	
	def __repr__(self):
		return f"Double({super().__repr__()})"

class ByteArray(bytearray):
	"Byte array"
	type_id = b'\x07'
	
	@classmethod
	def read_payload(self, f):
		count = unpack('i', f.read(4))
		return self(f.read(count))
	
	def write_payload(self, f):
		f.write(pack('i', len(self)))
		f.write(self)
	
	def __repr__(self):
		return f"ByteArray({super().__repr__()})"

class String(str):
	"UTF-8 String"
	type_id = b'\x08'
	
	@classmethod
	def read_payload(self, f):
		length = unpack('h', f.read(2))
		return self(f.read(length), 'utf-8')
	
	def write_payload(self, f):
		f.write(pack('h', len(self)))
		f.write(bytes(self, 'utf-8'))
	
	def __repr__(self):
		return f"String({super().__repr__()})"

class List:
	"Typed list of tags"
	type_id = b'\x09'
	
	def __init__(self, nbt_type, items=None):
		self.nbt_type = nbt_type
		self.items = items or list()
		
		for item in self.items:
			if type(item) != self.nbt_type:
				raise TypeError(f"NBT List of {self.nbt_type.__name__} cannot contain {item.__class__.__name__}")
	
	def __len__(self):
		return len(self.items)
	
	def __getitem__(self, index):
		return self.items[index]
	
	def __setitem__(self, index, item):
		if type(item) == self.nbt_type:
			self.items[index] = item
		else:
			raise TypeError(f"NBT List of {self.nbt_type.__name__} cannot contain {item.__class__.__name__}")
	
	def __delitem__(self, index):
		del self.items[index]
	
	def __iter__(self):
		return self.items.__iter__()
	
	def __contains__(self, item):
		return item in self.items
	
	def __add__(self, other):
		if type(other) != type(self):
			raise TypeError(f"Cannot add or concatinate NBT List with {other.__class__.__name__}")
		
		if self.nbt_type != other.nbt_type:
			raise TypeError(f"Cannot concatinate NBT List of {self.__class__.__name__} with NBT List of {other.__class__.__name__}")
		
		return List(self.nbt_type, self.items + other.items)
	
	def append(self, item):
		if type(item) == self.nbt_type:
			return self.items.append(item)
		else:
			raise TypeError(f"NBT List of {self.nbt_type.__name__} cannot contain {item.__class__.__name__}")
	
	@classmethod
	def read_payload(self, f):
		NbtType = TYPE_TO_CLASS_MAP[f.read(1)]
		count = unpack('i', f.read(4))
		return self(NbtType, [NbtType.read_payload(f) for i in range(count)])
	
	def write_payload(self, f):
		f.write(self.nbt_type.type_id)
		f.write(pack('i', len(self.items)))
		
		for tag in self.items:
			tag.write_payload(f)
	
	def __repr__(self):
		return f"List({self.nbt_type.__name__}, {self.items})"

class Compound(dict):
	"Dictionary-like structure for NBT data"
	type_id = b'\x0a'
	
	@classmethod
	def read_payload(self, f):
		compound = self()
		
		while True:
			key, value = read_tagged(f, True)
			
			if key == None:
				break
			
			compound[key] = value
		
		return compound
	
	def write_payload(self, f):
		for k, v in self.items():
			write_tagged(f, v, k)
		
		f.write(End.type_id)
	
	def rename(self, old_key, new_key):
		if old_key in self:
			self[new_key] = self[old_key]
			del self[old_key]
	
	def merge(self, compound):
		self |= compound
	
	def __repr__(self):
		return f"Compound({super().__repr__()})"

class IntArray(list):
	"Specialised type for a list of ints"
	type_id = b'\x0b'
	
	@classmethod
	def read_payload(self, f):
		count = unpack('i', f.read(4))
		return self([Int.read_payload(f) for i in range(count)])
	
	def write_payload(self, f):
		f.write(pack('i', len(self)))
		for v in self:
			f.write(pack('i', v))
	
	def __repr__(self):
		return f"IntArray({super().__repr__()})"

class LongArray(list):
	"Specialised type for a list of longs"
	type_id = b'\x0c'
	
	@classmethod
	def read_payload(self, f):
		count = unpack('i', f.read(4))
		return self([Long.read_payload(f) for i in range(count)])
	
	def write_payload(self, f):
		f.write(pack('i', len(self)))
		for v in self:
			f.write(pack('q', v))
	
	def __repr__(self):
		return f"LongArray({super().__repr__()})"

TYPES = {End, Byte, Short, Int, Long, Float, Double, ByteArray, String, List, Compound, IntArray, LongArray}

def read_tagged(f, named=False):
	"""
	Read a (possibly named) tagged value from the given file-like object
	"""
	
	Type = TYPE_TO_CLASS_MAP[f.read(1)]
	
	# print(f"read_tagged type={Type.__name__}")
	
	if not hasattr(Type, 'read_payload'):
		if named:
			return None, Type()
		else:
			return Type()
	
	if named:
		name_length = unpack('h', f.read(2))
		name = str(f.read(name_length), 'utf-8')
		value = Type.read_payload(f)
		
		# print(f"read_tagged name={name} value={value}")
		
		return name, value
	else:
		return Type.read_payload(f)

def write_tagged(f, obj, name=None):
	"""
	Write a (possibly named) tagged value to the given file-like object
	"""
	
	# print(f'write_tagged obj={obj} name={name}')
	
	if type(obj) not in TYPES:
		raise Exception(f"Object of type {obj.__class__.__name__} cannot be NBT encoded")
	
	f.write(obj.__class__.type_id)
	
	if name != None:
		name = bytes(name, 'utf-8')
		f.write(pack('h', len(name)))
		f.write(name)
	
	obj.write_payload(f)

TAG_CLASSES = (End, Byte, Short, Int, Long, Float, Double, ByteArray, String, List, Compound, IntArray, LongArray)
TYPE_TO_CLASS_MAP = {v.type_id: v for v in TAG_CLASSES}

def load(f):
	"""Load an NBT structure from the file-like object f. Does not preform any decompression."""
	return read_tagged(f, True)

def dump(f, obj, name):
	"""Dump an NBT structure to the file-like object f. Does not preform any compression."""
	return write_tagged(f, obj, name)

def load_bytes(b):
	"""Load a (possibly compressed) NBT structure from the given bytes-like object"""
	if b.startswith(b'\x1f\x8b'): b = gzip.decompress(b)
	bio = BytesIO(b)
	return read_tagged(bio, True)

# class VerboseBytesIO(BytesIO):
# 	def read(self, n):
# 		print(f"read({n}) = ", end='')
# 		result = super().read(n)
# 		print(result)
# 		return result

def dump_bytes(obj, name, compress=True):
	"""Dump a (optionally compressed) NBT structure to a bytes-like object"""
	bio = BytesIO()
	write_tagged(bio, obj, name)
	data = bio.getvalue()
	if compress: data = gzip.compress(data)
	return data

def load_file(path):
	return load_bytes(Path(path).read_bytes())

def dump_file(path, obj, name, compress=True):
	Path(path).write_bytes(dump_bytes(obj, name, compress))

if __name__ == "__main__":
	from sys import argv
	from pathlib import Path
	
	print("NBT Test")
	
	original_nbt = Path(argv[1]).read_bytes()
	name, nbt_object = load_bytes(original_nbt)
	data = dump_bytes(nbt_object, name, False)
	Path(f"{argv[1]}.rewritten.dat").write_bytes(data)
