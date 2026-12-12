// Regenerate the JWQ79803 MPW interface workbook from its project port list.
import { mkdtemp, rename, rm } from 'node:fs/promises';
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { homedir } from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url));
const template = path.join(root, 'doc/inputs/demo/interface_demo.xlsx');
const source = path.join(root, 'doc/inputs/JWQ79803_MPW_interface_ports.xlsx');
const output = path.join(root, 'doc/outputs/JWQ79803_MPW_analog_digital_interface.xlsx');
const require = createRequire(import.meta.url);
const bundledNode = path.join(homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node');
const entry = require.resolve('@oai/artifact-tool', { paths: [root, bundledNode] });
const { FileBlob, SpreadsheetFile } = await import(pathToFileURL(entry).href);
const load = async filename => SpreadsheetFile.importXlsx(await FileBlob.load(filename));
// Read actual Excel values, including cached formulas and explicit empty strings.
function readRows(filename) {
  const reader = [
    'import json, sys, openpyxl',
    'wb = openpyxl.load_workbook(sys.argv[1], read_only=True, data_only=True)',
    'rows = wb["interface"].iter_rows(max_col=23, values_only=True)',
    'print(json.dumps([[None if v == "" else v for v in row] for row in rows]))',
  ].join('\n');
  return JSON.parse(execFileSync('python', ['-c', reader, filename], { encoding: 'utf8' }));
}

// The widths allow for cell padding at the template's original column sizes.
const textWidths = [9, 22, 20, 8, 8, 14, 15, 6, 6, 6, 7, 5, 7, 22, 102, 9, 8, 8, 8, 8, 8, 8, 9];
function wrappedLines(value, width) {
  return String(value ?? '').split('\n').reduce((lines, paragraph) => {
    const units = Array.from(paragraph).reduce((sum, char) => sum + (char.codePointAt(0) > 255 ? 2 : 1), 0);
    return lines + Math.max(1, Math.ceil(units / width));
  }, 0);
}
const book = await load(template);
const sheet = book.worksheets.getItem('interface');
const headers = sheet.getRange('A2:W2').values[0];
const [sourceHeaders, ...rows] = readRows(source);
if (headers.some((h, i) => h !== sourceHeaders[i])) throw Error('Source and demo interface headers differ');
if (!rows.length) throw Error('Project port list is empty');
const topNames = new Set();
const coreNames = new Set();
const groups = [];
for (const [i, row] of rows.entries()) {
  const [group, top, core, width, direction] = row;
  if (group) groups.push({ name: group, start: i + 3 });
  if (!groups.length || !top || !core || topNames.has(top) || coreNames.has(core)) {
    throw Error('Missing group, missing port or duplicate port at source row ' + (i + 2));
  }
  const prefix = top.slice(0, 4).toLowerCase();
  const expectedDirection = { a2d_: 'input', d2a_: 'output' }[prefix];
  const declared = top.match(/<(\d+):(\d+)>$/);
  const expectedWidth = declared ? Math.abs(Number(declared[1]) - Number(declared[2])) + 1 : 1;
  if (!expectedDirection || direction !== expectedDirection || width !== expectedWidth) {
    throw Error('Port direction or width mismatch for ' + top);
  }
  topNames.add(top);
  coreNames.add(core);
}

// Preserve the demo's title bands and headings. Rebuild only the project groups.
const lastDemo = sheet.getUsedRange(true).rowCount;
const directionFormula = sheet.getRange('E3').formulas[0][0];
if (!directionFormula?.includes('B3')) throw Error('Missing template direction formula in E3');
sheet.getRange('A3:A' + lastDemo).unmerge();
sheet.getRange('A3:W' + lastDemo).clear({ applyTo: 'contents' });
const last = rows.length + 2;
sheet.getRange('A3:W' + last).values = rows;
sheet.getRange('E3:E' + last).formulas = rows.map((_, i) => [directionFormula.replace(/\bB3\b/g, 'B' + (i + 3))]);
for (const [i, { start }] of groups.entries()) {
  const end = (groups[i + 1]?.start ?? last + 1) - 1;
  if (end > start) sheet.mergeCells('A' + start + ':A' + end);
  if (groups[i].name.toUpperCase() === 'DFT') {
    sheet.getRange('B' + start + ':W' + end).format.wrapText = true;
    for (let n = start; n <= end; n++) {
      const row = rows[n - 3];
      const lines = Math.max(...row.map((cell, col) => wrappedLines(cell, textWidths[col])));
      sheet.getRange('A' + n + ':W' + n).format.rowHeight = Math.min(409, 7 + 17 * lines);
    }
  }
}

const info = book.worksheets.getItem('Info');
info.getRange('C4:C9').values = [
  ['JWQ79803 MPW'], ['数模接口表'], [null], ['1.2'], ['待评审（2026-12-05）'],
  ['端口清单：JWQ79803_MPW_interface_ports.xlsx。系统时钟、系统复位与 DFT 接口均从数字顶层视角描述。'],
];
info.getRange('C9').format.wrapText = true;
info.getRange('B9:C9').format.rowHeight = 60;
info.getRange('C12').values = [['dig_top']];
info.getRange('B18:C27').clear({ applyTo: 'contents' });
info.getRange('B18:C21').values = [
  ['Info', '项目信息'], ['Usage', '模板列说明'], ['History', '版本记录'], ['interface', '项目数模接口'],
];
info.getRange('B23:C27').values = [
  ['DFT 功能参考', 'JWQ79612_8244_analog_digital_interface.xlsx，interface 第 51–61 行。驱动来源见本表 interface 页 Source 列。'],
  ['MPW 扫描口令', 'JWQ79803_registers_user.xlsx，IPREGMAP_rel1.0.0 第 102–103 行，scan_mode 和 scan_fast。'],
  ['竞品引脚', 'Infineon TLE9180D-32QK 数据手册 §2.2 列出封装引脚及功能，未公开本表内部生产测试接口的定义。'],
  ['竞品自检', '同一手册 §13.9 描述器件自检模式。本表 DFT 组描述 MPW 生产测试接口。'],
  ['DFT 评审范围', 'DFT 各测试模式的取值为接口评审建议。MPW 顶层接线、ATE PAD 分配与扫描链插入待确认。'],
];
info.getRange('C23:C27').format.wrapText = true;
info.getRange('B23:C27').format.rowHeight = 76;
const history = book.worksheets.getItem('History');
history.getRange('A2:D2').values = [['1.0', '按接口 demo 格式生成 MPW 数模接口评审稿。', '2026-11-28', null]];
history.getRange('A3:D3').values = [['1.1', '保留系统时钟和复位，新增 11 条 DFT 接口。补充信号来源，并对照 TLE9180D-32QK §2.2 和 §13.9。', '2026-11-30', null]];
history.getRange('B3').format.wrapText = true;
history.getRange('A3:D3').format.rowHeight = 55;
history.getRange('A4:D4').values = [['1.2', 'DFT 组增加四个 OCC 相关 PLL 旁路、PLL 复位和 ATE 时钟接口。', '2026-12-05', null]];
history.getRange('B4').format.wrapText = true;
history.getRange('A4:D4').format.rowHeight = 40;

book.recalculate();
const temporary = await mkdtemp(path.join(path.dirname(output), '.interface-'));
try {
  const staged = path.join(temporary, 'interface.xlsx');
  await (await SpreadsheetFile.exportXlsx(book)).save(staged);
  // SpreadsheetFile's export can discard the split and shift grouped column
  // widths. Carry the original Excel view and dimensions into the deliverable.
  execFileSync('python', [path.join(root, 'doc/scripts/preserve_interface_template_layout.py'), template, staged]);
  const [, savedHeaders, ...check] = readRows(staged);
  if (headers.some((h, i) => h !== savedHeaders[i]) || check.slice(rows.length).some(row => row.some(v => v !== null))) {
    throw Error('Export changed headers or retained example ports');
  }
  for (const [i, row] of rows.entries()) {
    for (const [col, val] of row.entries()) {
      const actual = check[i][col];
      if (actual !== val) throw Error('Round-trip mismatch for ' + row[1] + ', ' + headers[col]);
    }
  }
  await rename(staged, output);
  console.log(rows.length + ' ports, ' + groups.length + ' groups -> ' + output);
} finally {
  await rm(temporary, { recursive: true, force: true });
}
