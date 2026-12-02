import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const projectRoot = process.cwd();
const requestPath = path.join(
  projectRoot,
  "reports",
  "m12_generic_oes_calibration_acquisition_v0.1.0",
  "request.json",
);
const outputDir = path.join(
  projectRoot,
  "outputs",
  "arspectwin-calibration-v0.1.0",
);
const previewDir = path.join(
  process.env.TEMP ?? "C:/Users/15418/AppData/Local/Temp",
  "arspectwin-m12-calibration-preview",
);
const outputPath = path.join(
  outputDir,
  "generic_oes_calibration_acquisition_v0.1.0.xlsx",
);

const request = JSON.parse(await fs.readFile(requestPath, "utf8"));
await fs.mkdir(outputDir, { recursive: true });
await fs.mkdir(previewDir, { recursive: true });

const workbook = Workbook.create();
const fontName = "Arial";
const colors = {
  navy: "#183B56",
  teal: "#0F6B78",
  header: "#1F4E78",
  paleBlue: "#DCEAF7",
  paleAmber: "#FFF2CC",
  paleGray: "#F2F4F7",
  paleRed: "#FCE8E6",
  border: "#C9D2DC",
  text: "#1F2937",
  white: "#FFFFFF",
};

function columnName(index) {
  let value = index + 1;
  let name = "";
  while (value > 0) {
    const remainder = (value - 1) % 26;
    name = String.fromCharCode(65 + remainder) + name;
    value = Math.floor((value - 1) / 26);
  }
  return name;
}

function setupSheet(sheet, widthColumns = 8) {
  sheet.showGridLines = false;
  sheet.tabColor = colors.teal;
  const lastColumn = columnName(widthColumns - 1);
  sheet.getRange(`A1:${lastColumn}24`).format.font = {
    name: fontName,
    size: 10,
    color: colors.text,
  };
}

function titleBlock(sheet, title, subtitle, widthColumns) {
  const lastColumn = columnName(widthColumns - 1);
  sheet.getRange(`A1:${lastColumn}1`).merge();
  sheet.getRange("A1").values = [[title]];
  sheet.getRange(`A1:${lastColumn}1`).format = {
    fill: colors.navy,
    font: { name: fontName, size: 16, bold: true, color: colors.white },
    verticalAlignment: "center",
  };
  sheet.getRange(`A1:${lastColumn}1`).format.rowHeight = 30;
  sheet.getRange(`A2:${lastColumn}2`).merge();
  sheet.getRange("A2").values = [[subtitle]];
  sheet.getRange(`A2:${lastColumn}2`).format = {
    fill: colors.paleBlue,
    font: { name: fontName, size: 10, italic: true, color: colors.text },
    wrapText: true,
    verticalAlignment: "center",
  };
  sheet.getRange(`A2:${lastColumn}2`).format.rowHeight = 54;
}

function headerRow(sheet, address) {
  sheet.getRange(address).format = {
    fill: colors.header,
    font: { name: fontName, size: 10, bold: true, color: colors.white },
    wrapText: true,
    verticalAlignment: "center",
    borders: { preset: "all", style: "thin", color: colors.border },
  };
  sheet.getRange(address).format.rowHeight = 32;
}

function inputArea(sheet, address) {
  sheet.getRange(address).format = {
    fill: colors.paleAmber,
    font: { name: fontName, size: 10, color: colors.text },
    borders: { preset: "all", style: "thin", color: colors.border },
    verticalAlignment: "center",
  };
}

function addMachineSheet(name, title, table, widths) {
  const sheet = workbook.worksheets.add(name);
  const count = table.columns.length;
  setupSheet(sheet, count);
  titleBlock(
    sheet,
    title,
    "黄色区域用于录入真实采集值；当前所有单元格均为空，空白表示缺失而不是 0。导出时只保留第 4 行表头及已录入数据。",
    count,
  );
  const lastColumn = columnName(count - 1);
  sheet.getRange(`A4:${lastColumn}4`).values = [table.columns];
  headerRow(sheet, `A4:${lastColumn}4`);
  inputArea(sheet, `A5:${lastColumn}24`);
  sheet.getRange(`A5:${lastColumn}24`).values = Array.from(
    { length: 20 },
    () => Array(count).fill(null),
  );
  widths.forEach((width, index) => {
    sheet.getRange(`${columnName(index)}1:${columnName(index)}24`).format.columnWidth = width;
  });
  sheet.freezePanes.freezeRows(4);
  return sheet;
}

const readme = workbook.worksheets.add("Read Me");
setupSheet(readme, 6);
titleBlock(
  readme,
  "通用 OES 光谱仪标定采集工作簿",
  "用途：采集规划与数据录入。状态保持阻塞，直至真实标定文件通过机器校验和具名人工评审。",
  6,
);
readme.getRange("A4:B11").values = [
  ["字段", "当前值"],
  ["request_id", request.request_id],
  ["status", request.status],
  ["instrument_model_id", request.instrument.model_id],
  ["instrument_config_sha256", request.instrument.config_file_sha256],
  ["request_content_sha256", `sha256:${request.content_sha256}`],
  ["wavelength_medium", request.instrument.wavelength_medium],
  ["calibration_values_present", false],
];
headerRow(readme, "A4:B4");
readme.getRange("A5:B11").format.borders = {
  preset: "all",
  style: "thin",
  color: colors.border,
};
readme.getRange("A13:F13").merge();
readme.getRange("A13").values = [["关键边界"]];
headerRow(readme, "A13:F13");
readme.getRange("A14:F17").merge();
readme.getRange("A14").values = [[
  "通用仪器 YAML 中的波段、ILSF、响应和探测器参数仅为仿真假设，不是实测标定。机器数据页的空白单元格不能解释为零。不得静默填补、平滑、合并或删除失败采集。完成后应保存原始导出及来源、版本、访问日期、SHA-256 和权利状态，并通过 EXP-AR-v1.0.0 接收校验。",
]];
readme.getRange("A14:F17").format = {
  fill: colors.paleRed,
  font: { name: fontName, size: 11, bold: true, color: colors.text },
  wrapText: true,
  verticalAlignment: "center",
  borders: { preset: "all", style: "thin", color: colors.border },
};
readme.getRange("A1:A20").format.columnWidth = 32;
readme.getRange("B1:B20").format.columnWidth = 48;
readme.getRange("C1:F20").format.columnWidth = 14;
readme.getRange("B5:B11").format.wrapText = true;
readme.freezePanes.freezeRows(4);

const metadata = workbook.worksheets.add("Acquisition Metadata");
setupSheet(metadata, 6);
titleBlock(
  metadata,
  "采集与来源元数据",
  "每个标定会话逐字段填写。若字段不适用，状态写 not_applicable 并在备注说明，不得用 0 代替。",
  6,
);
metadata.getRange("A4:F4").values = [[
  "field_id",
  "unit_or_format",
  "required_value",
  "status",
  "rationale",
  "notes_or_failure_reason",
]];
headerRow(metadata, "A4:F4");
const metadataRows = request.required_metadata.map((record) => [
  record.field_id,
  record.unit_or_format,
  null,
  record.status,
  record.rationale,
  null,
]);
metadata.getRange(`A5:F${4 + metadataRows.length}`).values = metadataRows;
metadata.getRange(`A5:F${4 + metadataRows.length}`).format.borders = {
  preset: "all",
  style: "thin",
  color: colors.border,
};
metadata.getRange(`C5:D${4 + metadataRows.length}`).format.fill = colors.paleAmber;
metadata.getRange(`F5:F${4 + metadataRows.length}`).format.fill = colors.paleAmber;
metadata.getRange(`D5:D${4 + metadataRows.length}`).dataValidation = {
  rule: { type: "list", values: ["missing", "recorded", "not_applicable", "rejected"] },
};
metadata.getRange(`A5:F${4 + metadataRows.length}`).format.wrapText = true;
[28, 23, 30, 18, 58, 42].forEach((width, index) => {
  metadata.getRange(`${columnName(index)}1:${columnName(index)}24`).format.columnWidth = width;
});
metadata.freezePanes.freezeRows(4);

const tableByRole = Object.fromEntries(request.tables.map((table) => [table.role, table]));
addMachineSheet(
  "Wavelength",
  "波长标定 / Wavelength calibration",
  tableByRole.wavelength_calibration,
  [18, 24, 38],
);
addMachineSheet(
  "ILSF",
  "仪器线型 / ILSF calibration",
  tableByRole.ilsf_calibration,
  [24, 24, 30],
);
addMachineSheet(
  "Relative Response",
  "相对响应 / Relative response",
  tableByRole.relative_response_calibration,
  [24, 28, 36],
);
addMachineSheet(
  "Dark Spectrum",
  "匹配暗场 / Dark spectrum",
  tableByRole.dark_spectrum,
  [22, 22],
);
const detectorMask = addMachineSheet(
  "Detector Mask",
  "探测器掩膜 / Detector mask",
  tableByRole.detector_mask,
  [22, 20, 20, 22],
);
detectorMask.getRange("B5:D24").dataValidation = {
  rule: { type: "list", values: [0, 1] },
};

const acceptance = workbook.worksheets.add("Acceptance");
setupSheet(acceptance, 5);
titleBlock(
  acceptance,
  "人工验收清单",
  "本工作簿不预设数值阈值。评审者必须记录标准、证据和具名结论；当前所有项目均为 pending。",
  5,
);
acceptance.getRange("A4:E4").values = [[
  "check_id",
  "check",
  "evidence_required",
  "decision",
  "reviewer_notes",
]];
headerRow(acceptance, "A4:E4");
const acceptanceRows = request.human_acceptance_checks.map((record) => [
  record.check_id,
  record.check,
  record.evidence_required,
  record.decision,
  null,
]);
acceptance.getRange(`A5:E${4 + acceptanceRows.length}`).values = acceptanceRows;
acceptance.getRange(`A5:E${4 + acceptanceRows.length}`).format = {
  borders: { preset: "all", style: "thin", color: colors.border },
  wrapText: true,
  verticalAlignment: "center",
};
acceptance.getRange(`D5:E${4 + acceptanceRows.length}`).format.fill = colors.paleAmber;
acceptance.getRange(`D5:D${4 + acceptanceRows.length}`).dataValidation = {
  rule: { type: "list", values: ["pending", "accepted", "rejected"] },
};
[34, 64, 52, 18, 48].forEach((width, index) => {
  acceptance.getRange(`${columnName(index)}1:${columnName(index)}16`).format.columnWidth = width;
});
acceptance.freezePanes.freezeRows(4);

const keyChecks = [];
for (const [sheetName, range] of [
  ["Read Me", "A1:F17"],
  ["Acquisition Metadata", "A1:F21"],
  ["Wavelength", "A1:C8"],
  ["ILSF", "A1:C8"],
  ["Relative Response", "A1:C8"],
  ["Dark Spectrum", "A1:B8"],
  ["Detector Mask", "A1:D8"],
  ["Acceptance", "A1:E11"],
]) {
  const check = await workbook.inspect({
    kind: "table",
    range: `${sheetName}!${range}`,
    include: "values,formulas",
    tableMaxRows: 24,
    tableMaxCols: 8,
    maxChars: 1800,
  });
  keyChecks.push({ sheetName, inspection: check.ndjson });
}

const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!",
  options: { useRegex: true, maxResults: 300 },
  summary: "final formula error scan",
});

const previewPaths = [];
for (const sheetName of [
  "Read Me",
  "Acquisition Metadata",
  "Wavelength",
  "ILSF",
  "Relative Response",
  "Dark Spectrum",
  "Detector Mask",
  "Acceptance",
]) {
  const preview = await workbook.render({
    sheetName,
    autoCrop: "all",
    scale: 1,
    format: "png",
  });
  const previewPath = path.join(previewDir, `${sheetName.replaceAll(" ", "_")}.png`);
  await fs.writeFile(previewPath, new Uint8Array(await preview.arrayBuffer()));
  previewPaths.push(previewPath);
}

const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(outputPath);

console.log(JSON.stringify({ outputPath, previewPaths, keyChecks, formulaErrors: errors.ndjson }));
