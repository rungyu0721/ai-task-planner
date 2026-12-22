// 我的目標：列出所有目標與各自的完成進度；可依狀態篩選，或以關鍵字搜尋目標與任務（第十一週）。
import { api, escapeHtml, formatDate, isOverdue, PRIORITY, progressOf, STATUS } from './api.js?v=2';

const list = document.getElementById('goal-list');
const searchInput = document.getElementById('goal-search');
const taskResults = document.getElementById('task-results');

const STATUS_LABEL = { active: '進行中', completed: '已完成', archived: '已封存' };
const FILTERS = [
  { key: 'all', label: '全部' },
  { key: 'active', label: '進行中' },
  { key: 'completed', label: '已完成' },
  { key: 'archived', label: '已封存' },
];

let goals = [];
let tasksByGoal = new Map();
let filter = 'all';
let result = null; // 搜尋結果；null 表示沒有在搜尋

async function load() {
  try {
    goals = await api('/goals');
    // 目標數量不多，直接逐一取得任務來計算進度。
    const taskLists = await Promise.all(goals.map(goal => api(`/goals/${goal.id}/tasks`)));
    tasksByGoal = new Map(goals.map((goal, i) => [goal.id, taskLists[i]]));
    render();
  } catch (error) {
    list.innerHTML = `<div class="tp-alert tp-alert--error"><b>載入失敗</b>${escapeHtml(error.message)}</div>`;
  }
}

function render() {
  if (goals.length === 0) {
    document.querySelector('.app-toolbar').hidden = true;
    list.innerHTML = `<section class="tp-card app-empty">
      <p>還沒有任何目標。</p>
      <a href="new-goal.html" class="tp-btn tp-btn--primary">建立第一個目標</a></section>`;
    return;
  }
  const matched = result ? new Set(result.goals.map(goal => goal.id)) : null;
  const candidates = matched ? goals.filter(goal => matched.has(goal.id)) : goals;
  document.getElementById('goal-tabs').innerHTML = FILTERS.map(({ key, label }) => {
    const count = candidates.filter(goal => key === 'all' || goal.status === key).length;
    const on = key === filter;
    return `<button type="button" role="tab" aria-selected="${on}" class="tp-tab app-tab${on ? ' tp-tab--on' : ''}"
      data-filter="${key}">${label} ${count}</button>`;
  }).join('');

  const shown = candidates.filter(goal => filter === 'all' || goal.status === filter);
  list.innerHTML = shown.length
    ? shown.map(goal => goalCard(goal, tasksByGoal.get(goal.id) ?? [])).join('')
    : `<p class="tp-muted app-empty">${result ? '沒有符合的目標。' : '這個分類沒有目標。'}</p>`;

  taskResults.hidden = !result;
  if (result) {
    document.getElementById('task-results-count').textContent = `${result.tasks.length} 個`;
    document.getElementById('task-results-list').innerHTML = result.tasks.length
      ? result.tasks.map(taskRow).join('')
      : '<p class="tp-muted app-empty">沒有符合的任務。</p>';
  }
}

function goalCard(goal, tasks) {
  const { done, total, percent } = progressOf(tasks);
  const deadline = goal.target_date ? `目標期限 ${formatDate(goal.target_date)}` : '未設定期限';
  const overdue = tasks.filter(isOverdue).length;
  const overdueNote = overdue ? ` · <span class="app-overdue-note">${overdue} 個任務逾期</span>` : '';
  return `<a class="tp-card app-goal-card" href="goal-detail.html?id=${goal.id}">
    <div class="tp-row" style="justify-content:space-between">
      <h2 class="tp-h2">${escapeHtml(goal.title)}</h2>
      ${goal.status === 'active' ? '' : `<span class="tp-chip tp-chip--${goal.status === 'completed' ? 'done' : 'todo'}">${STATUS_LABEL[goal.status]}</span>`}
    </div>
    <p class="tp-sm tp-muted" style="margin:4px 0 12px">${deadline}${overdueNote}</p>
    <div class="tp-row" style="flex-wrap:nowrap;gap:16px">
      <div class="tp-bar" style="flex:1"><i style="width:${percent}%"></i></div>
      <span class="tp-sm app-num">${done} / ${total} · ${percent}%</span>
    </div></a>`;
}

function taskRow(task) {
  const status = STATUS[task.status];
  const priority = PRIORITY[task.priority];
  const overdue = isOverdue(task);
  const meta = [];
  if (task.due_date) meta.push(`<span class="tp-due">截止 ${formatDate(task.due_date, true)}</span>`);
  meta.push(`<span>· ${escapeHtml(task.goal_title)}</span>`);
  return `<a class="tp-task app-row-link${task.status === 'completed' ? ' tp-task--done' : ''}${overdue ? ' tp-task--overdue' : ''}"
    href="goal-detail.html?id=${task.goal_id}">
    <span class="tp-check${task.status === 'completed' ? ' tp-check--on' : ''}" aria-hidden="true"></span>
    <div><div class="tp-task__title">${escapeHtml(task.title)}</div><div class="tp-task__meta">${meta.join('')}</div></div>
    <div class="tp-task__side">${overdue ? '<span class="tp-chip tp-chip--overdue">逾期</span>' : ''}
      <span class="tp-chip tp-chip--${status.chip}">${status.label}</span>
      <span class="tp-prio tp-prio--${priority.cls}">${priority.label}</span></div></a>`;
}

document.addEventListener('click', event => {
  const tab = event.target.closest('[data-filter]');
  if (!tab) return;
  filter = tab.dataset.filter;
  render();
});

// 輸入停頓一下才搜尋，避免每打一個字就送出請求。
let searchTimer;
let searchId = 0;
searchInput.addEventListener('input', () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(async () => {
    const keyword = searchInput.value.trim();
    const id = ++searchId;
    if (!keyword) {
      result = null;
    } else {
      try {
        const found = await api(`/search?q=${encodeURIComponent(keyword)}`);
        if (id !== searchId) return; // 已經有更新的搜尋，丟掉舊結果
        result = found;
      } catch (error) {
        list.innerHTML = `<div class="tp-alert tp-alert--error"><b>搜尋失敗</b>${escapeHtml(error.message)}</div>`;
        return;
      }
    }
    render();
  }, 250);
});

load();
