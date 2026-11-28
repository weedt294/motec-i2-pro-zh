"""Translate display labels in the bundled MoTeC workspace templates."""

from pathlib import Path
from xml.etree import ElementTree as ET
import argparse


NAMES = {
    'Acceleration': '加速', 'Brake Temp Rainbow': '制动温度彩色赛道图', 'Brakes': '制动',
    'Braking': '制动分析', 'Boost': '增压', 'Chan Report': '通道报告', 'Channel Report': '通道报告',
    'Default': '默认', 'Diff Controller': '差速器控制', 'Drive By Wire': '电子节气门',
    'Drive Line': '传动系统', 'Driver': '车手', 'Driver General': '车手概览', 'EGTs': '排气温度',
    'Engine': '发动机', 'Engine Health': '发动机状态', 'Friction Circle': '附着圆',
    'Fuel': '燃油', 'Fuel / Ign': '燃油/点火', 'Fuel ': '燃油', 'Gauges': '仪表', 'Gearing': '挡位',
    'General': '常规', 'Graph': '图表', 'Ignition': '点火', 'Lap Report': '圈次报告',
    'Lap Reports': '圈次报告', 'Mixture': '混合气', 'Mixture Map': '混合气图',
    'Oil Pressure': '机油压力', 'Reports': '报告', 'RPM Histo': '转速直方图',
    'RPM Histogram': '转速直方图', 'Samples': '示例', 'Scatter': '散点图', 'Section Report': '分段报告',
    'Section Times': '分段用时', 'Spare': '备用', 'Spare1': '备用 1', 'Spare2': '备用 2',
    'Steering': '转向', 'Susp FFT': '悬架 FFT', 'Susp Histo': '悬架直方图',
    'Susp Positions': '悬架位移', 'Susp Velocities': '悬架速度', 'Suspension': '悬架',
    'Track Report': '赛道报告', 'Transmission': '传动系统', 'Tyre Temps': '轮胎温度', 'Tyres': '轮胎',
}

CAPTIONS = {
    'Air Temp Inlet': '进气温度', 'Bat Volts ECU': 'ECU 电压', 'Battery Volts': '电池电压',
    'Brake Status': '制动状态', 'Brakes': '制动', 'Centre Diff Lock': '中央差速器锁止',
    'Coolant Temperature': '冷却液温度', 'Corr Speed': '校正车速', 'Corrected Speed': '校正车速',
    'ECU Battery Voltage': 'ECU 电池电压', 'Eng Oil Pres': '机油压力', 'Eng Oil Temp': '机油温度',
    'Engine Oil Pressure': '机油压力', 'Engine Oil Temperature': '机油温度', 'Engine RPM': '发动机转速',
    'Engine Speed': '发动机转速', 'Engine Temp': '发动机温度', 'Exhaust Lambda': '排气 λ 值',
    'Fuel Inj Duty': '喷油占空比', 'Fuel Injector Primary Duty Cycle': '主喷油器占空比',
    'Fuel Pres': '燃油压力', 'Fuel Pressure': '燃油压力', 'G Force Lat': '横向加速度',
    'G Force Long': '纵向加速度', 'G Long': '纵向加速度', 'Gear': '挡位', 'Ground Speed': '地速',
    'Ign Advance': '点火提前角', 'Ignition Timing': '点火正时', 'Inlet Air Temperature': '进气温度',
    'Inlet Manifold Pressure': '进气歧管压力', 'Lambda 1': 'λ 值 1', 'Lambda 2': 'λ 值 2',
    'Manifold Pres': '歧管压力', 'SDC Mode': 'SDC 模式', 'Speed Front': '前轮速度',
    'Speed Rear': '后轮速度', 'Steered Angle': '转向角', 'Throttle Pos': '节气门开度',
    'Throttle Position': '节气门开度', 'Wheel Slip': '车轮滑移',
    'Channel Report - Selected Laps': '通道报告（选定圈次）',
    'Channel Report - For Selected Laps': '通道报告（选定圈次）',
    'Channel Report - For All Laps': '通道报告（全部圈次）',
    'Channel Report - Splits (Selected Runs)': '通道报告（选定运行区间的分段）',
    'Channel Report - Laps': '通道报告（圈次）',
    'Channel Report - Track Sections (Selected Laps)': '通道报告（选定圈次的赛道分段）',
    'Channel Report - Track Sections (for Selected Laps)': '通道报告（选定圈次的赛道分段）',
    'Channel Report for Selected Laps': '通道报告（选定圈次）',
    'Channel Report for All Laps': '通道报告（全部圈次）',
    'Channel Report - All Laps (for Selected Outings)': '通道报告（选定出场的全部圈次）',
    'Time Report - Track Sections (All Laps)': '时间报告（全部圈次的赛道分段）',
    'Time Report - Selected Stages': '时间报告（选定赛段）',
    'Time Report - All Stages (for Selected Outings)': '时间报告（选定出场的全部赛段）',
    'Time Report - Splits (Selected Runs)': '时间报告（选定运行区间的分段）',
}
CAPTIONS.update({f'Exhaust Temp {number}': f'排气温度 {number}' for number in range(1, 9)})

GROUPS = {
    'Summary': '摘要', 'File': '文件', 'Weather': '天气', 'Device': '设备', 'Vehicle': '车辆',
    'Run Details': '运行详情', 'Statistics': '统计信息',
}


def localize(source: Path, destination: Path) -> int:
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    tree = ET.parse(source, parser=parser)
    root = tree.getroot()
    changes = 0

    def apply(node, key, mapping):
        nonlocal changes
        value = node.get(key)
        if value in mapping:
            node.set(key, mapping[value])
            changes += 1

    for node in root.iter():
        if node.tag in {'Workbook', 'Worksheet'}:
            apply(node, 'Name', NAMES)
        elif node.tag == 'Workbooks':
            apply(node, 'Active', NAMES)
        elif node.tag == 'Worksheets':
            apply(node, 'ActiveChild', NAMES)
        elif node.tag == 'Control':
            apply(node, 'Caption', CAPTIONS)
        elif source.name == 'Details.xml' and node.tag == 'Group':
            apply(node, 'Name', GROUPS)

    for group, child, attribute in [('Workbooks', 'Workbook', 'Active'), ('Worksheets', 'Worksheet', 'ActiveChild')]:
        for node in root.iter(group):
            target = node.get(attribute)
            if target and target not in {entry.get('Name') for entry in node.findall(child)}:
                raise ValueError(f'{source}: {attribute} refers to missing name {target!r}')
    if changes:
        destination.parent.mkdir(parents=True, exist_ok=True)
        tree.write(destination, encoding='utf-8', xml_declaration=True)
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path(r'C:\Program Files\MoTeC\i2\1.1\Profiles'))
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parent / 'localized' / 'Profiles')
    args = parser.parse_args()
    files = sorted(path for path in args.source.rglob('*')
                   if path.suffix in {'.i2wsp', '.i2wkb'} or path.name == 'Details.xml')
    count = sum(localize(path, args.output / path.relative_to(args.source)) for path in files)
    print(f'{count} display labels in {len(files)} template files')


if __name__ == '__main__':
    main()
