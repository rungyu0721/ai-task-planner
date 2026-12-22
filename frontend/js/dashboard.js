// 首頁（第九週）：統計卡片、近期任務（今天／本週／逾期）、整體完成率與各目標進度。
import {
  api, daysUntil, escapeHtml, formatDate, PRIORITY, showToast, STATUS, taskLinks, todayISO,
} from './api.js?v=2';
import { completionRing, goalProgressList } from './charts.js?v=2';

const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六'];
const TABS = [
  { key: 'today', label: '今天', empty: '今天沒有到期的任務。', match: task => daysUntil(task.due_date) <= 0 },
  { key: 'week', label: '本週', empty: '未來 7 天沒有到期的任務。', match: () => true },
  { key: 'overdue', label: '逾期', empty: '沒有逾期的任務，做得好！', match: task => daysUntil(task.due_date) < 0 },
];
let stats = null;
let tab = 'today';

async function load() {
  try {
    stats = await api(`/stats?today=${todayISO()}`);
    render();
  } catch (error) {
    document.getElementById('dashboard').innerHTML =
      `<div class="tp-alert tp-alert--error"><b>載入失敗</b>${escapeHtml(error.message)}</div>`;
  }
}

function render() {
  const now = new Date();
  const hour = now.getHours();
  document.getElementById('today-label').textContent =
    `${now.getMonth() + 1} 月 ${now.getDate()} 日 星期${WEEKDAYS[now.getDay()]}`;
  document.getElementById('greeting').textContent = hour < 11 ? '早安' : hour < 18 ? '午安' : '晚安';
  document.getElementById('summary').textContent = stats.total === 0
    ? '還沒有任務，先建立一個目標，讓 AI 幫你拆解吧。'
    : `今天有 ${stats.due_today} 件任務到期${stats.overdue ? `，${stats.overdue} 件已經逾期` : ''}。`;

  document.getElementById('stat-cards').innerHTML = [
    statCard('總任務數', stats.total, `${stats.goal_count} 個進行中的目標`),
    statCard('已完成', stats.completed, `本週 +${stats.completed_this_week}`, 'var(--status-done)'),
    statCard('未完成', stats.in_progress + stats.todo, `含進行中 ${stats.in_progress} 件`, 'var(--status-doing)'),
    statCard('逾期', stats.overdue, stats.overdue ? '點擊查看' : '目前沒有', 'var(--status-overdue)', 'overdue'),
  ].join('');

  document.getElementById('task-tabs').innerHTML = TABS.map(({ key, label, match }) => {
    const on = key === tab;
    const count = stats.upcoming.filter(match).length;
    return `<button type="button" role="tab" aria-selected="${on}" class="tp-tab app-tab${on ? ' tp-tab--on' : ''}"
      data-filter="${key}">${label} ${count}</button>`;
  }).join('');
  const current = TABS.find(item => item.key === tab);
  const shown = stats.upcoming.filter(current.match);
  document.getElementById('upcoming').innerHTML = shown.length
    ? shown.map(taskRow).join('')
    : `<p class="tp-muted app-empty">${stats.total ? current.empty : '還沒有任何任務。'}</p>`;

  document.getElementById('ring').innerHTML = completionRing(stats.completion_rate);
  document.getElementById('legend').innerHTML = [
    ['var(--status-done)', '已完成', stats.completed],
    ['var(--status-doing)', '進行中', stats.in_progress],
    ['var(--status-todo)', '待辦', stats.todo],
    ['var(--status-overdue)', '其中逾期', stats.overdue],
  ].map(([color, label, count]) => `<span><i class="tp-swatch" style="background:${color}"></i>${label}<b>${count}</b></span>`).join('');
  document.getElementById('goal-progress').innerHTML = goalProgressList(stats.goals);
}

function statCard(label, value, hint, color, filter) {
  const swatch = color ? `<span class="tp-swatch" style="background:${color}"></span>` : '';
  const overdue = filter === 'overdue';
  const tag = overdue && value ? 'button' : 'div';
  return `<${tag} class="tp-stat${overdue ? ' tp-stat--overdue' : ''}${tag === 'button' ? ' app-stat-button' : ''}"
    ${tag === 'button' ? `type="button" data-filter="${filter}"` : ''}>
    <div class="tp-stat__label">${swatch}${label}</div><div class="tp-stat__num">${value}</div>
    <div class="tp-stat__hint">${hint}</div></${tag}>`;
}

function taskRow(task) {
  const days = daysUntil(task.due_date);
  const overdue = days < 0;
  const due = overdue ? `${formatDate(task.due_date, true)} 已逾期 ${-days} 天`
    : days === 0 ? '今天到期' : days === 1 ? '明天到期' : `${formatDate(task.due_date, true)} 到期`;
  const meta = [`<span class="tp-due">${due}</span>`];
  if (task.estimated_minutes) meta.push(`<span>預估 ${task.estimated_minutes} 分鐘</span>`);
  meta.push(`<a class="app-link" href="goal-detail.html?id=${task.goal_id}">${escapeHtml(task.goal_title)}</a>`);
  const status = STATUS[task.status];
  const priority = PRIORITY[task.priority];
  return `<div class="tp-task${overdue ? ' tp-task--overdue' : ''}" data-id="${task.id}">
    <button type="button" class="tp-check app-check" data-action="complete" aria-label="標記完成：${escapeHtml(task.title)}"></button>
    <div><div class="tp-task__title">${escapeHtml(task.title)}</div>
      <div class="tp-task__meta">${meta.join('')}</div>${taskLinks(task, task.goal_title)}</div>
    <div class="tp-task__side">${overdue ? '<span class="tp-chip tp-chip--overdue">逾期</span>' : ''}
      <span class="tp-chip tp-chip--${status.chip}">${status.label}</span>
      <span class="tp-prio tp-prio--${priority.cls}">${priority.label}</span></div></div>`;
}

document.addEventListener('click', async event => {
  const filter = event.target.closest('[data-filter]');
  if (filter) {
    tab = filter.dataset.filter;
    render();
    if (filter.classList.contains('app-stat-button')) document.getElementById('task-card').scrollIntoView({ behavior: 'smooth' });
    return;
  }
  const button = event.target.closest('[data-action="complete"]');
  if (!button) return;
  const task = stats.upcoming.find(item => item.id === Number(button.closest('[data-id]').dataset.id));
  button.disabled = true;
  try {
    await api(`/tasks/${task.id}`, { method: 'PATCH', body: { status: 'completed' } });
    showToast(`已完成「${task.title}」`);
    await load();
  } catch (error) {
    showToast(error.message, 'error');
    button.disabled = false;
  }
});

load();
