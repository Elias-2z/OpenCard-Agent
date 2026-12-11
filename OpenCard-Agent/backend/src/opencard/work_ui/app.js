const $ = (id) => document.getElementById(id);
const versionUrl = (id) => `/api/versions/${encodeURIComponent(id)}`;
const states = {
  RECEIVED: "待生成", SPECIFYING: "分析需求", PLANNING: "生成布局", GENERATING: "生成源码",
  VALIDATING: "编译验证", COMPLETED: "已完成", BLOCKED_ENVIRONMENT: "环境受限",
  WAITING_INPUT: "等待补充需求", FAILED: "生成失败", CANCELLED: "已取消",
};
const categories = {
  text_truncated: "文字截断", wrong_component: "组件选错", missing_required: "缺少必需内容",
  layout_density: "布局过密", other: "其他",
};
const errors = {
  TASK_NOT_FOUND: "找不到该作品版本。请确认请求 ID 和任务目录。",
  FEEDBACK_NODE_NOT_IN_LAYOUT: "该组件不属于所选版本和尺寸。",
  FEEDBACK_SIZE_NOT_IN_LAYOUT: "这个版本没有所选尺寸。",
  MODIFY_PARENT_NOT_EDITABLE: "当前版本暂时无法继续编辑。",
  TASK_WORKER_BUSY: "有另一个任务正在生成。稍后可对本版本点击「开始生成」。",
  MISSING_API_KEY: "服务尚未配置 DeepSeek API 密钥。",
  MODEL_AUTH_FAILED: "DeepSeek 密钥验证失败。",
};
let current = null;
let comparison = null;
let openSequence = 0;
let compareSequence = 0;
let activeGeneration = false;
let savingFeedback = false;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function notice(id, message = "", error = false) {
  const node = $(id);
  node.textContent = message;
  node.classList.toggle("error", error);
}

async function api(url, payload) {
  const options = payload === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload),
  };
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(errors[data.code] || data.message || "操作失败。");
  return data;
}

function setOptions(id, entries, selected) {
  $(id).replaceChildren(...entries.map(([value, label]) => new Option(label, value)));
  if (entries.some(([value]) => value === selected)) $(id).value = selected;
}

function saveLocation() {
  if (!current) return;
  const params = new URLSearchParams({request: current.task.requestId});
  if (comparison) params.set("compare", comparison.task.requestId);
  if ($("card-size").value) params.set("size", $("card-size").value);
  history.replaceState(null, "", `?${params}`);
}

function sizeLabel(size) { return size.replace("x", "×"); }
function versionLabel(view, siblings) {
  return `v${view.version}${siblings.filter((item) => item.version === view.version).length > 1
    ? ` · ${view.requestId.slice(-6)}` : ""}`;
}
function variantFor(view, size) {
  return view?.layout?.variants.find((item) => item.size === size);
}
function sampleValue(sample, field) {
  const value = sample?.[field];
  return value == null ? "" : typeof value === "object" ? JSON.stringify(value) : String(value);
}

function renderNode(node, sample) {
  if (["column", "row", "grid"].includes(node.type)) {
    const box = element("div", null, `diagram-${node.type}`);
    box.append(...node.children.map((child) => renderNode(child, sample)));
    return box;
  }
  let value;
  if (node.type === "text") value = node.value.literal ?? sampleValue(sample, node.value.field);
  if (node.type === "metric") value = `${node.label} ${sampleValue(sample, node.field)}${node.unit}`;
  if (node.type === "progress") {
    value = `${sampleValue(sample, node.valueField)} / ${sampleValue(sample, node.maxField)}`;
  }
  if (node.type === "image") value = node.alt;
  if (node.type === "list") {
    const rows = sample?.[node.field];
    value = Array.isArray(rows) && rows.length
      ? rows.slice(0, node.maxItems).map((row) => [
        sampleValue(row, node.item.titleField), sampleValue(row, node.item.subtitleField),
      ].filter(Boolean).join(" · ")).join("\n")
      : node.emptyText;
  }
  const term = element("div", value, "diagram-text");
  if (node.style?.role) term.dataset.role = node.style.role;
  if (node.style?.align) term.dataset.align = node.style.align;
  if (node.style?.color) term.dataset.color = node.style.color;
  return term;
}

function renderCard(target, detail, size, image) {
  const variant = variantFor(detail, size);
  if (image) {
    const picture = element("img");
    picture.alt = `${sizeLabel(size)} 卡片预览`;
    picture.width = image.width;
    picture.src = image.url;
    picture.addEventListener("error", () => {
      target.replaceChildren(element("p", "登记的预览截图无法读取。", "muted"));
    });
    target.replaceChildren(picture);
  } else if (variant) {
    const card = element("div", null, "card-preview");
    card.dataset.size = size;
    card.dataset.theme = detail.layout.theme;
    const source = detail.sourceText[size]?.filter((text) => text.trim()) || [];
    if (source.length) {
      const column = element("div", null, "diagram-column");
      source.forEach((text, index) => {
        const line = element("div", text, "diagram-text");
        if (index === 0) line.dataset.role = "title";
        column.append(line);
      });
      card.append(column);
    } else {
      card.append(renderNode(variant.root, detail.sample));
    }
    target.replaceChildren(card);
  } else {
    target.replaceChildren(element("p", detail ? "这个版本暂无所选尺寸的布局。" : "请选择对比版本。", "muted"));
  }
}

function renderFeedback() {
  const size = $("card-size").value;
  const variant = variantFor(current, size);
  const nodes = [["", "整个卡片"]];
  function collect(node) {
    if (node.children) node.children.forEach(collect);
    else if (/^[a-z][a-z0-9_-]{0,63}$/.test(node.id)) {
      const label = node.value?.literal || node.value?.field || node.label || node.type;
      nodes.push([node.id, `${label.slice(0, 55)} · ${node.id}`]);
    }
  }
  if (variant) collect(variant.root);
  setOptions("feedback-node", nodes, "");
  $("send-feedback").disabled = !variant || savingFeedback;
  $("feedback-scope").textContent = variant
    ? `将关联 ${versionLabel(current.task, current.versions)} · ${sizeLabel(size)}`
    : "生成该尺寸的布局后可提交反馈。";
  const records = current.feedback.filter((item) => item.size === size);
  $("feedback-history").replaceChildren(...records.slice().reverse().map((item) => {
    const row = element("li");
    row.append(element("strong", categories[item.category] || item.category));
    row.append(element("p", item.description));
    return row;
  }));
}

function renderComparison(preferredSize, resetFeedback = true) {
  const own = current.layout?.variants.map((item) => item.size) || [];
  const other = comparison?.layout?.variants.map((item) => item.size) || [];
  const common = own.filter((size) => other.includes(size));
  const sizes = own.length ? own : other;
  const suitable = common.length ? common : sizes;
  const selected = sizes.includes(preferredSize) ? preferredSize
    : suitable.includes("2x4") ? "2x4" : suitable[0];
  setOptions("card-size", sizes.map((size) => [size, sizeLabel(size)]), selected);
  $("card-size").disabled = !sizes.length;
  const size = $("card-size").value;
  const ownImages = current.screenshots.filter((image) => image.size === size);
  const otherImages = comparison?.screenshots.filter((image) => image.size === size) || [];
  const matched = ownImages.map((left) => [
    left, otherImages.find((right) => left.width === right.width && left.height === right.height
      && left.dataCase === right.dataCase),
  ]).filter((pair) => pair[1]);
  const [left, right] = matched.find((pair) => pair[0].dataCase === "normal")
    || matched[0] || (!comparison ? [ownImages[0], null] : []);
  const sourcePreview = [current, comparison].filter(Boolean).every(
    (detail) => detail.sourceText[size]?.some((line) => line.trim()),
  );
  $("preview-mode").textContent = left
    ? `已登记预览 · ${left.width}×${left.height} vp · ${left.dataCase}`
    : `${sourcePreview ? "源码文字预览" : "布局示意"} · 缺少可用于同视口对比的登记截图`;
  $("current-caption").textContent = `当前 · ${versionLabel(current.task, current.versions)}`;
  $("compare-caption").textContent = comparison
    ? `对比 · ${versionLabel(comparison.task, current.versions)}` : "对比版本";
  renderCard($("current-preview"), current, size, left);
  renderCard($("compare-preview"), comparison, size, right);
  if (resetFeedback) renderFeedback();
  saveLocation();
}

async function openVersion(request, preferredComparison, size) {
  const sequence = ++openSequence;
  ++compareSequence;
  notice("page-status", "正在打开作品…");
  try {
    const detail = await api(versionUrl(request));
    if (sequence !== openSequence) return;
    const options = detail.versions.filter((item) => item.requestId !== request);
    const compareId = options.find((item) => item.requestId === preferredComparison)?.requestId
      || options.find((item) => item.requestId === detail.task.modifyOfRequestId)?.requestId
      || options.at(-1)?.requestId;
    const other = compareId ? await api(versionUrl(compareId)) : null;
    if (sequence !== openSequence) return;
    current = detail;
    comparison = other;
    $("workspace").hidden = false;
    $("work-list").value = detail.rootId;
    $("work-title").textContent = detail.title || detail.description.slice(0, 70);
    $("version-state").textContent = states[detail.task.state] || detail.task.state;
    $("description").value = detail.description;
    $("description").readOnly = !detail.editable;
    $("generate").disabled = !detail.editable || activeGeneration;
    $("resume").hidden = detail.task.state !== "RECEIVED";
    $("resume").disabled = activeGeneration;
    $("request-meta").textContent = detail.task.requestId;
    $("feedback-text").value = "";
    notice("feedback-status");
    notice("edit-status", detail.task.errorCode
      ? errors[detail.task.errorCode] || `生成状态：${detail.task.errorCode}`
      : detail.task.pendingQuestions[0]?.question || "", Boolean(detail.task.errorCode));
    const option = (item) => [
      item.requestId, `${versionLabel(item, detail.versions)} · ${item.description.slice(0, 30)}`,
    ];
    setOptions("current-version", detail.versions.map(option), request);
    setOptions("compare-version", [["", "不对比"], ...options.map(option)], compareId || "");
    renderComparison(size);
    notice("page-status");
  } catch (error) {
    if (sequence === openSequence) {
      if (current) $("current-version").value = current.task.requestId;
      notice("page-status", error.message, true);
    }
  }
}

async function generate(existingId) {
  if (activeGeneration || !current) return;
  const from = current.task.requestId;
  const size = $("card-size").value;
  const sequence = openSequence;
  activeGeneration = true;
  $("generate").disabled = $("resume").disabled = true;
  notice("edit-status", "正在生成新版本，请稍候…");
  let activeId = existingId;
  try {
    if (!activeId) {
      const idempotencyKey = crypto.randomUUID();
      const child = await api(versionUrl(from) + "/modify", {
        description: $("description").value.trim(), idempotencyKey,
      });
      activeId = child.requestId;
      if (openSequence === sequence) await openVersion(activeId, from, size);
    }
    if (current?.task.requestId === activeId) {
      notice("edit-status", "正在生成新版本，请稍候…");
    }
    const task = await api(versionUrl(activeId) + "/advance", {});
    if (current?.task.requestId === activeId) {
      await openVersion(activeId, task.modifyOfRequestId, size);
      if (current?.task.requestId === activeId && task.state === "COMPLETED") {
        notice("edit-status", "新版本已生成。");
      }
    }
  } catch (error) {
    if ([from, activeId].includes(current?.task.requestId)) notice("edit-status", error.message, true);
  } finally {
    activeGeneration = false;
    $("generate").disabled = !current?.editable;
    $("resume").disabled = false;
  }
}

$("open-work").addEventListener("submit", (event) => {
  event.preventDefault();
  openVersion($("request-id").value.trim());
});
$("work-list").addEventListener("change", () => {
  if ($("work-list").value) openVersion($("work-list").value);
});
$("current-version").addEventListener("change", () => {
  const previous = current.task.requestId;
  const next = $("current-version").value;
  const compareId = comparison?.task.requestId;
  openVersion(next, compareId === next ? previous : compareId, $("card-size").value);
});
$("compare-version").addEventListener("change", async () => {
  const sequence = ++compareSequence;
  const id = $("compare-version").value;
  try {
    const detail = id ? await api(versionUrl(id)) : null;
    if (sequence !== compareSequence) return;
    comparison = detail;
    renderComparison($("card-size").value, false);
  } catch (error) {
    if (sequence === compareSequence) notice("page-status", error.message, true);
  }
});
$("card-size").addEventListener("change", () => {
  $("feedback-text").value = "";
  notice("feedback-status");
  renderComparison($("card-size").value);
});
$("edit-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (current?.editable) generate();
});
$("resume").addEventListener("click", () => generate(current.task.requestId));
$("feedback-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const size = $("card-size").value;
  const detail = current;
  if (savingFeedback || !variantFor(detail, size)) return;
  savingFeedback = true;
  $("send-feedback").disabled = true;
  const node = $("feedback-node").value;
  try {
    const item = await api(versionUrl(detail.task.requestId) + "/feedback", {
      category: $("feedback-category").value,
      description: $("feedback-text").value.trim(),
      size, nodeIds: node ? [node] : [], artifactRefs: [detail.layoutRef],
    });
    if (current?.task.requestId === item.requestId) {
      if (!current.feedback.some((record) => record.feedbackId === item.feedbackId)) {
        current.feedback.push(item);
      }
      if ($("card-size").value === size) {
        $("feedback-text").value = "";
        notice("feedback-status", "反馈已保存并关联到此布局。");
        renderFeedback();
      }
    }
  } catch (error) {
    if (current === detail && $("card-size").value === size) {
      notice("feedback-status", error.message, true);
    }
  } finally {
    savingFeedback = false;
    $("send-feedback").disabled = !variantFor(current, $("card-size").value);
  }
});

const params = new URLSearchParams(location.search);
try {
  const works = await api("/api/works");
  setOptions("work-list", [["", "选择已有作品"], ...works.map((work) => [
    work.requestId, work.description.slice(0, 85),
  ])], "");
  const initial = params.get("request") || works[0]?.requestId;
  if (initial) await openVersion(initial, params.get("compare"), params.get("size"));
  else notice("page-status", "这个任务目录还没有作品。");
} catch (error) {
  notice("page-status", error.message, true);
}
