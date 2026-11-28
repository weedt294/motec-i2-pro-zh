"""Read Windows PE resource leaves without loading executable code."""

from pathlib import Path
import struct


def resource_locations(image: bytes) -> tuple[dict, int]:
    pe = struct.unpack_from('<I', image, 0x3c)[0]
    assert image[pe:pe + 4] == b'PE\0\0'
    section_count = struct.unpack_from('<H', image, pe + 6)[0]
    optional_size = struct.unpack_from('<H', image, pe + 20)[0]
    optional = pe + 24
    directory = optional + (112 if image[optional:optional + 2] == b'\x0b\x02' else 96)
    resource_rva = struct.unpack_from('<I', image, directory + 16)[0]
    sections = [
        struct.unpack_from('<IIII', image, optional + optional_size + index * 40 + 8)
        for index in range(section_count)
    ]

    def offset(rva):
        for _, address, size, position in sections:
            if address <= rva < address + size:
                return position + rva - address
        raise ValueError(f'No raw section for RVA {rva:#x}')

    if not resource_rva:
        return {}, optional + 64
    root = offset(resource_rva)
    leaves = {}

    def read_directory(position, key):
        named, numeric = struct.unpack_from('<HH', image, position + 12)
        for index in range(named + numeric):
            name, child = struct.unpack_from('<II', image, position + 16 + index * 8)
            if name & 0x80000000:
                start = root + (name & 0x7fffffff)
                length = struct.unpack_from('<H', image, start)[0]
                name = image[start + 2:start + 2 + length * 2].decode('utf-16le')
            child_key = (*key, name)
            if child & 0x80000000:
                read_directory(root + (child & 0x7fffffff), child_key)
            else:
                entry = root + child
                rva, size = struct.unpack_from('<II', image, entry)
                leaves[child_key] = (offset(rva), size, entry + 8)

    read_directory(root, ())
    return leaves, optional + 64


def read_resources(path: Path) -> dict:
    image = path.read_bytes()
    locations, _ = resource_locations(image)
    return {key: (image[start:start + size], struct.unpack_from('<I', image, entry)[0])
            for key, (start, size, entry) in locations.items()}


def read_string_block(data: bytes) -> list[str]:
    entries = []
    offset = 0
    for _ in range(16):
        length = struct.unpack_from('<H', data, offset)[0] * 2
        offset += 2
        entries.append(data[offset:offset + length].decode('utf-16le'))
        offset += length
    if offset != len(data):
        raise ValueError('Unexpected string table size')
    return entries
