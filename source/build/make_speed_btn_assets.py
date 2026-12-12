import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / 'build/speed_btn_assets'
OUT = ROOT / 'build/ios/dylib/speed_btn_assets.h'
NAMES = (
    ('1', 'btn1'), ('1', 'btn2'),
    ('2', 'btn1'), ('2', 'btn2'),
    ('4', 'btn1'), ('4', 'btn2'),
)


def fmt(name, data):
    lines = [f'static const unsigned char {name}[] = {{']
    for i in range(0, len(data), 16):
        lines.append(','.join(f'0x{b:02x}' for b in data[i:i + 16]) + ',')
    lines.append('};')
    lines.append(f'static const unsigned int {name}_len = {len(data)};')
    return '\n'.join(lines)


def main():
    parts = ['#pragma once']
    for mult, btn in NAMES:
        key = f'speed_x{mult}_{btn}'
        path = SRC / f'{key}_s1.png'
        assert path.is_file(), path
        parts.append(fmt(f'exv_{key}_png', path.read_bytes()))
    OUT.write_text('\n'.join(parts) + '\n', encoding='utf-8')
    print('wrote', OUT, OUT.stat().st_size)


if __name__ == '__main__':
    main()
