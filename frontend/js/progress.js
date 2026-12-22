// 進度分析（第十週）：完成率與狀態分布、每週完成數、各目標進度，以及需要注意的任務；可只看某個目標。
import { api, daysUntil, escapeHtml, formatDate, PRIORITY, STATUS, todayISO } from './api.js?v=2';
import { goalProgressList, statusBars, weeklyChart } from './charts.js?v=2';

const goalSelect = document.getElementById('goal-filter');
let goalsLoaded = false;

async function load() {
  const goalId = goalSelect.value;
  try {
    const stats = await api(`/stats?today=${todayISO()}${goalId ? `&goal_id=${goalId}` : ''}`);
    if (!goalsLoaded) {
      goalSelect.innerHTML += stats.goals.map(goal =>
        `<option value="${goal.id}">${escapeHtml(goal.title)}</option>`).join('');
      goalsLoaded = true;
    }
    render(stats, Boolean(goalId));
  } catch (error) {
    document.getElementById('progress').innerHTML =
      `<div class="tp-alert tp-alert--error"><b>載入失敗</b>${escapeHtml(error.message)}</div>`;
  }
}

function render(stats, filtered) {
  const diff = stats.completed_this_week - stats.completed_last_week;
  document.getElementById('stat-cards').innerHTML = [
    card('完成率', `${stats.completion_rate}%`, `共 ${stats.total} 個任務`),
    card('已完成', stats.completed, `本週 ${stats.completed_this_week} 件 · 上週 ${stats.completed_last_week} 件`, 'var(--status-done)'),
    card('未完成', stats.in_progress + stats.todo, `含進行中 ${stats.in_progress} 件`, 'var(--status-doing)'),
    card('逾期', stats.overdue, stats.overdue ? '需要處理' : '目前沒有', 'var(--status-overdue)', true),
  ].join('');
  document.getElementById('status-chart').innerHTML = stats.total
    ? statusBars(stats) : '<p class="tp-sm tp-muted" style="margin:0">還沒有任務。</p>';
  document.getElementById('weekly-caption').textContent =
    `本週 vs 上週：${diff > 0 ? '+' : ''}${diff}`;
  drawWeekly(stats.weekly);
  document.getElementById('goals-card').hidden = filtered;
  document.getElementById('goals-list').innerHTML = goalProgressList(stats.goals);
  document.getElementById('attention').innerHTML = stats.attention.length
    ? stats.attention.map(attentionRow).join('')
    : '<p class="tp-muted app-empty">沒有需要注意的任務。</p>';
}

function card(label, value, hint, color, overdue = false) {
  const swatch = color ? `<span class="tp-swatch" style="background:${color}"></span>` : '';
  return `<div class="tp-stat${overdue ? ' tp-stat--overdue' : ''}"><div class="tp-stat__label">${swatch}${label}</div>
    <div class="tp-stat__num">${value}</div><div class="tp-stat__hint">${hint}</div></div>`;
}

function attentionRow(task) {
  const overdue = task.reason === 'overdue';
  const reason = overdue
    ? `${formatDate(task.due_date, true)} 已逾期 ${-daysUntil(task.due_date)} 天`
    : `${formatDate(task.updated_at.slice(0, 10), true)} 之後沒有更新`;
  const status = STATUS[task.status];
  const priority = PRIORITY[task.priority];
  return `<a class="tp-task app-row-link${overdue ? ' tp-task--overdue' : ''}" href="goal-detail.html?id=${task.goal_id}">
    <span class="tp-check" aria-hidden="true"></span>
    <div><div class="tp-task__title">${escapeHtml(task.title)}</div>
      <div class="tp-task__meta"><span class="tp-due">${reason}</span><span>· ${escapeHtml(task.goal_title)}</span></div></div>
    <div class="tp-task__side">${overdue ? '<span class="tp-chip tp-chip--overdue">逾期</span>' : ''}
      <span class="tp-chip tp-chip--${status.chip}">${status.label}</span>
      <span class="tp-prio tp-prio--${priority.cls}">${priority.label}</span></div></a>`;
}

function drawWeekly(weekly) {
  const box = document.getElementById('weekly-chart');
  box.innerHTML = weeklyChart(weekly, Math.max(280, box.clientWidth));
  box.weekly = weekly;
}

// 視窗大小改變時依新寬度重畫。
let resizeTimer;
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    const box = document.getElementById('weekly-chart');
    if (box.weekly) drawWeekly(box.weekly);
  }, 150);
});

goalSelect.addEventListener('change', load);
load();
