"""Build the MoTeC i2 Pro 1.1.6.904 Simplified Chinese resource DLL."""

import argparse
from collections import Counter
import hashlib
from pathlib import Path
import re
import shutil
import string
import struct
import subprocess
import tempfile

from pe_resources import read_resources, read_string_block, resource_locations


ROOT = Path(__file__).resolve().parent
LANGUAGE = 1033  # Resource lookup ID used by both of the vendor's language DLLs.
SOURCE_SHA256 = '52ecb45ee8515aa9f80f00c44bcb716227524e0b8636509038c7788d43ebf0dd'
CAPTION = re.compile(rb'(s=\x00\x00\x00)([^\x00]*)\x00')
MNEMONIC = re.compile(r'(?<!&)&([A-Za-z0-9])')
FORMATTER = string.Formatter()
ESCAPES = {r'\r': '\r', r'\n': '\n', r'\t': '\t', r'\0': '\0', r'\\': '\\'}


def read_translations(filename):
    table = {}
    for number, line in enumerate((ROOT / filename).read_text(encoding='utf-8-sig').splitlines(), 1):
        if not line.strip() or line.startswith('#'):
            continue
        key, translation = line.split('\t', 1)
        key = re.sub(r'\\[rnt0\\]', lambda m: ESCAPES[m[0]], key)
        if key in table or not translation.strip():
            raise ValueError(f'{filename}:{number}: duplicate key or empty translation')
        table[key] = re.sub(r'\\[rnt0\\]', lambda m: ESCAPES[m[0]], translation)
    return table


def fields(text):
    return Counter((name, spec, conversion) for _, name, spec, conversion in FORMATTER.parse(text)
                   if name is not None)


def write_string_block(entries):
    encoded = (entry.encode('utf-16le') for entry in entries)
    return b''.join(struct.pack('<H', len(data) // 2) + data for data in encoded)


def translate_resources(resources, string_table, caption_table):
    output = {}
    translated_ids = set()
    used_captions = Counter()

    def translate_caption(match):
        original = match[2].decode('utf-8')
        visible = MNEMONIC.sub(r'\1', original)
        base = re.sub(r'\s*(?:\.\.\.|:)$', '', visible).strip()
        translation = caption_table.get(visible) or caption_table.get(base)
        if not translation:
            return match[0]

        used_captions[visible if visible in caption_table else base] += 1
        mnemonic = MNEMONIC.search(original)
        if mnemonic:
            translation += f'(&{mnemonic[1].upper()})'
        if visible.endswith('...') and not translation.endswith('...'):
            translation += '...'
        elif visible.endswith(':') and not translation.endswith('：'):
            translation += '：'
        return match[1] + translation.encode('utf-8') + b'\0'

    for key, (original, _) in resources.items():
        kind, block, locale = key
        if locale != LANGUAGE:
            continue
        if kind == 6:
            entries = read_string_block(original)
            for index, source in enumerate(entries):
                identifier = (block - 1) * 16 + index
                if identifier not in string_table:
                    continue
                translation = string_table[identifier]
                if not source or fields(source) != fields(translation):
                    raise ValueError(f'String {identifier}: formatting fields differ from {source!r}')
                if any(source.count(code) != translation.count(code) for code in ('\r', '\n', '\t', '\0')):
                    raise ValueError(f'String {identifier}: control characters differ from {source!r}')
                if '\0' in source and source.split('\0')[1:] != translation.split('\0')[1:]:
                    raise ValueError(f'String {identifier}: file filter patterns differ from the source')
                entries[index] = translation
                translated_ids.add(identifier)
            changed = write_string_block(entries)
        elif kind == 'UIFILE':
            changed = CAPTION.sub(translate_caption, original)
        else:
            continue

        if changed != original:
            output[key] = changed

    if missing := string_table.keys() - translated_ids:
        raise ValueError(f'String IDs absent from this i2.exe: {sorted(missing)}')
    return output, translated_ids, used_captions


def build_dll(resources, output, windres, linker):
    def alignment(size):
        return b'\0' * (-size % 4)

    def descriptor(value):
        if isinstance(value, int):
            return struct.pack('<HH', 0xffff, value)
        return value.encode('utf-16le') + b'\0\0'

    def record(kind, name, locale, data):
        names = descriptor(kind) + descriptor(name)
        header = names + alignment(len(names)) + struct.pack('<IHHII', 0, 0, locale, 0, 0)
        return struct.pack('<II', len(data), len(header) + 8) + header + data + alignment(len(data))

    with tempfile.TemporaryDirectory(prefix='motec-i2-') as directory:
        work = Path(directory)
        with (work / 'language.res').open('wb') as resource_file:
            resource_file.write(record(0, 0, 0, b''))
            for (kind, name, locale), data in resources.items():
                resource_file.write(record(kind, name, locale, data))
        subprocess.run([windres, '-F', 'pe-x86-64', '-J', 'res', '-O', 'coff',
                        'language.res', 'language.o'], cwd=work, check=True)
        dll = work / 'i2.lang-zh.dll'
        subprocess.run([linker, '-m', 'i386pep', '--dll', '--entry', '0',
                        '--no-insert-timestamp', '--strip-all',
                        '-o', dll.name, 'language.o'], cwd=work, check=True)

        # windres can leave PE resource metadata uninitialized for named types.
        image = bytearray(dll.read_bytes())
        locations, checksum_offset = resource_locations(image)
        for _, _, codepage_offset in locations.values():
            struct.pack_into('<II', image, codepage_offset, 1252, 0)
        struct.pack_into('<I', image, checksum_offset, 0)
        dll.write_bytes(image)

        actual = {key: data for key, (data, _) in read_resources(dll).items()}
        if actual != resources:
            raise ValueError('The compiled PE resource set differs from the translated resources')
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dll, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--i2', type=Path, default=Path(r'C:\Program Files\MoTeC\i2\1.1\i2.exe'))
    parser.add_argument('--output', type=Path, default=ROOT / 'i2.lang-zh.dll')
    args = parser.parse_args()

    if hashlib.sha256(args.i2.read_bytes()).hexdigest() != SOURCE_SHA256:
        parser.error('The supplied i2.exe does not match MoTeC i2 Pro x64 1.1.6.904')
    windres = shutil.which('windres')
    linker = shutil.which('ld')
    if not windres or not linker:
        parser.error('Add the MSYS2 UCRT64 binutils (windres and ld) to PATH')

    resource_map = read_resources(args.i2)
    strings = {int(key): value for key, value in read_translations('strings.zh-CN.tsv').items()}
    captions = read_translations('captions.zh-CN.tsv')
    translations, ids, used_captions = translate_resources(resource_map, strings, captions)
    build_dll(translations, args.output, windres, linker)
    types = Counter(key[0] for key in translations)
    print(f'{len(ids)} string IDs across {types[6]} blocks')
    print(f'{used_captions.total()} captions across {types["UIFILE"]} UI files')
    print(f'SHA256 {hashlib.sha256(args.output.read_bytes()).hexdigest()}')
    print(args.output)


if __name__ == '__main__':
    main()
