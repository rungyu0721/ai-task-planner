// AI 任務預覽（第八週）：顯示 AI 草稿，可修改、刪除、調整順序、新增或重新產生；確認後一次儲存目標與任務。
import { api, escapeHtml, formatDate, loadDraft, PRIORITY, saveDraft, showToast } from './api.js?v=2';

const list = document.getElementById('draft-list');
let draft = loadDraft(); // { goal: 使用者填的目標, plan: AI 回傳的草稿 }
let edited = false;

function start() {
  if (!draft?.plan?.tasks) {
    document.getElementById('no-draft').hidden = false;
    return;
  }
  document.getElementById('draft-page').hidden = false;
  renderInfo();
  renderTasks();
}

function renderInfo() {
  const { goal, plan } = draft;
  document.title = `AI 任務草稿：${goal.title}｜智慧任務規劃`;
  document.getElementById('draft-title').textContent = goal.title;
  document.getElementById('draft-model').textContent = `由 ${plan.model_name} 產生`;
  document.getElementById('draft-summary').textContent = plan.summary;
  document.getElementById('draft-assumptions').innerHTML =
    plan.assumptions.map(item => `<li>${escapeHtml(item)}</li>`).join('');
  document.getElementById('draft-assumptions-card').hidden = plan.assumptions.length === 0;
  document.getElementById('draft-goal').textContent = [
    goal.target_date ? `希望完成日期：${formatDate(goal.target_date)}` : '希望完成日期：未設定',
    goal.weekly_hours ? `每週可用時間：${goal.weekly_hours} 小時` : '每週可用時間：未設定',
    goal.description ? `說明：${goal.description}` : '',
  ].filter(Boolean).join('\n');
}

function renderTasks() {
  const tasks = draft.plan.tasks;
  list.innerHTML = tasks.length
    ? tasks.map(taskRow).join('')
    : '<p class="tp-muted app-empty">沒有任務了，按「＋ 加一個任務」新增，或重新產生。</p>';
  list.querySelectorAll('textarea').forEach(fitHeight);
  renderStats();
}

// 說明欄依內容自動長高，長的說明不會被切掉。
function fitHeight(textarea) {
  textarea.style.height = 'auto';
  textarea.style.height = `${textarea.scrollHeight + 2}px`;
}

function taskRow(task, index) {
  const last = index === draft.plan.tasks.length - 1;
  const options = Object.entries(PRIORITY).map(([value, { label }]) =>
    `<option value="${value}"${value === task.priority ? ' selected' : ''}>${label}</option>`).join('');
  const name = escapeHtml(task.title || `第 ${index + 1} 個任務`);
  return `<div class="app-draft-row" data-index="${index}">
    <span class="app-draft-num">${String(index + 1).padStart(2, '0')}</span>
    <div class="app-draft-main">
      <input class="tp-input app-draft-title" data-field="title" value="${escapeHtml(task.title)}" maxlength="200" placeholder="任務名稱" aria-label="任務名稱">
      <textarea class="tp-input app-draft-desc" data-field="description" rows="1" maxlength="10000" placeholder="說明（選填）" aria-label="${name}的說明">${escapeHtml(task.description)}</textarea>
      <div class="app-draft-fields">
        <label>優先 <select class="tp-input" data-field="priority" aria-label="${name}的優先級">${options}</select></label>
        <label>日期 <input class="tp-input" type="date" data-field="due_date" value="${task.due_date ?? ''}" aria-label="${name}的建議日期"></label>
        <label>預估 <input class="tp-input app-draft-minutes" type="number" min="1" step="1" data-field="estimated_minutes" value="${task.estimated_minutes ?? ''}" aria-label="${name}的預估分鐘"> 分鐘</label>
        <label class="app-draft-link">連結 <input class="tp-input" type="url" data-field="link" value="${escapeHtml(task.link ?? '')}" maxlength="2000" placeholder="https://…（選填）" aria-label="${name}的連結"></label>
        ${task.link ? `<a class="app-task-link" href="${escapeHtml(task.link)}" target="_blank" rel="noopener noreferrer">試開 ↗</a>` : ''}
      </div>
    </div>
    <div class="app-draft-actions">
      <button type="button" class="tp-btn tp-btn--ghost tp-btn--sm" data-action="up" aria-label="上移：${name}"${index === 0 ? ' disabled' : ''}>↑</button>
      <button type="button" class="tp-btn tp-btn--ghost tp-btn--sm" data-action="down" aria-label="下移：${name}"${last ? ' disabled' : ''}>↓</button>
      <button type="button" class="tp-btn tp-btn--ghost tp-btn--sm app-danger" data-action="remove" aria-label="刪除：${name}">✕</button>
    </div></div>`;
}

function renderStats() {
  const tasks = draft.plan.tasks;
  const minutes = tasks.reduce((sum, task) => sum + (task.estimated_minutes || 0), 0);
  const dates = tasks.map(task => task.due_date).filter(Boolean).sort();
  const parts = [`共 ${tasks.length} 個任務`, `預估 ${Math.round(minutes / 6) / 10} 小時`];
  if (dates.length) parts.push(`最後一項 ${formatDate(dates.at(-1), true)}`);
  document.getElementById('draft-stats').textContent = parts.join(' · ');
  const saveButton = document.getElementById('save-button');
  saveButton.textContent = `確認並儲存 ${tasks.length} 個任務`;
  saveButton.disabled = tasks.length === 0;
}

// 直接修改欄位：只更新資料與統計，不重畫列表，游標才不會跳掉。
list.addEventListener('input', event => {
  const field = event.target.dataset.field;
  if (!field) return;
  const task = draft.plan.tasks[Number(event.target.closest('[data-index]').dataset.index)];
  const value = event.target.value;
  if (field === 'estimated_minutes') task[field] = value === '' ? null : Number(value);
  else if (field === 'due_date' || field === 'link') task[field] = value.trim() || null;
  else task[field] = value;
  if (event.target.tagName === 'TEXTAREA') fitHeight(event.target);
  event.target.classList.remove('tp-input--error');
  edited = true;
  saveDraft(draft);
  renderStats();
});

document.addEventListener('click', async event => {
  const button = event.target.closest('[data-action]');
  if (!button || button.disabled) return;
  const index = Number(button.closest('[data-index]')?.dataset.index);
  const tasks = draft?.plan.tasks;
  const actions = {
    up: () => tasks.splice(index - 1, 0, ...tasks.splice(index, 1)),
    down: () => tasks.splice(index + 1, 0, ...tasks.splice(index, 1)),
    remove: () => tasks.splice(index, 1),
    add: () => tasks.push({ title: '', description: '', priority: 'medium', due_date: null, estimated_minutes: 30, link: null }),
    regenerate,
    cancel,
    save,
  };
  const action = button.dataset.action;
  if (!actions[action]) return;
  if (['up', 'down', 'remove', 'add'].includes(action)) {
    actions[action]();
    edited = true;
    saveDraft(draft);
    renderTasks();
    if (action === 'add') list.querySelector('.app-draft-row:last-child [data-field="title"]').focus();
    return;
  }
  await actions[action](button);
});

async function regenerate(button) {
  if (edited && !confirm('重新產生會取代目前的草稿，你做的修改將會消失。確定嗎？')) return;
  const label = button.textContent;
  setBusy(true);
  button.textContent = 'AI 拆解中，可能需要 1 分鐘…';
  try {
    draft.plan = await api('/ai/plan', { method: 'POST', body: draft.goal });
    edited = false;
    saveDraft(draft);
    renderInfo();
    renderTasks();
    showToast(`已重新產生（${draft.plan.model_name}）`);
  } catch (error) {
    showToast(error.message, 'error');
  } finally {
    button.textContent = label;
    setBusy(false);
  }
}

function cancel() {
  if (!confirm('確定要放棄這份草稿嗎？目標和任務都不會儲存。')) return;
  saveDraft(null);
  location.href = 'new-goal.html';
}

async function save() {
  if (!checkTasks()) return;
  setBusy(true);
  const tasks = draft.plan.tasks.map(({ title, description, priority, due_date, estimated_minutes, link }) =>
    ({ title, description, priority, due_date, estimated_minutes, link: link ?? null }));
  try {
    const goal = await api('/ai/save', {
      method: 'POST', body: { goal: draft.goal, summary: draft.plan.summary, tasks },
    });
    saveDraft(null);
    location.href = `goal-detail.html?id=${goal.id}`;
  } catch (error) {
    showToast(error.message, 'error');
    setBusy(false);
  }
}

// 任務名稱不可空白，預估時間須為正整數；有錯就標紅並移到第一個錯誤。
function checkTasks() {
  const invalid = [];
  list.querySelectorAll('.app-draft-row').forEach(row => {
    const title = row.querySelector('[data-field="title"]');
    const minutes = row.querySelector('[data-field="estimated_minutes"]');
    if (!title.value.trim()) invalid.push(title);
    if (minutes.value !== '' && !(Number.isInteger(Number(minutes.value)) && Number(minutes.value) >= 1)) invalid.push(minutes);
    const link = row.querySelector('[data-field="link"]');
    if (link.value.trim() && !/^https?:\/\/\S+$/.test(link.value.trim())) invalid.push(link);
  });
  invalid.forEach(input => input.classList.add('tp-input--error'));
  if (invalid.length) {
    invalid[0].focus();
    showToast('有任務名稱空白、預估時間或連結格式不正確，請修正標紅的欄位。', 'error');
  }
  return invalid.length === 0;
}

function setBusy(busy) {
  document.querySelectorAll('button').forEach(button => { button.disabled = busy; });
  if (!busy) renderTasks(); // 恢復上移／下移按鈕在頭尾的停用狀態
}

start();
