// 第九、十週：首頁與進度分析共用的圖表（以 SVG 繪製，顏色沿用 tokens.css 的狀態色）。
import { escapeHtml, formatDate } from './api.js?v=2';

// 完成率圓環：只畫「已完成」一段，中間顯示百分比。
export function completionRing(percent, label = '完成率') {
  const radius = 60;
  const length = 2 * Math.PI * radius;
  const done = (length * percent) / 100;
  return `<svg width="150" height="150" viewBox="0 0 150 150" role="img" aria-label="${label} ${percent}%">
    <circle cx="75" cy="75" r="${radius}" fill="none" class="s-track" stroke-width="14"/>
    ${percent > 0 ? `<circle cx="75" cy="75" r="${radius}" fill="none" class="s-done" stroke-width="14"
      stroke-dasharray="${done.toFixed(1)} ${(length - done).toFixed(1)}" transform="rotate(-90 75 75)"/>` : ''}
    <text x="50%" y="49%" text-anchor="middle" class="c-ink" style="font:700 28px var(--font-num)">${percent}%</text>
    <text x="50%" y="63%" text-anchor="middle" class="c-muted" style="font-size:12px">${label}</text></svg>`;
}

// 任務狀態分布：每個狀態一列橫條，旁邊直接標出數量與比例（不靠顏色辨識）。
export function statusBars(stats) {
  const rows = [
    { label: '已完成', count: stats.completed, color: 'var(--status-done)' },
    { label: '進行中', count: stats.in_progress, color: 'var(--status-doing)' },
    { label: '待辦', count: stats.todo, color: 'var(--status-todo)' },
  ];
  const share = count => (stats.total ? Math.round((count / stats.total) * 100) : 0);
  const bars = rows.map(({ label, count, color }) => `<div class="app-status-row" title="${label}：${count} 件（${share(count)}%）">
      <span class="app-status-row__label">${label}</span>
      <div class="app-status-row__track"><i style="width:${share(count)}%;background:${color}"></i></div>
      <span class="app-num app-status-row__value">${count}<span class="tp-muted"> · ${share(count)}%</span></span></div>`).join('');
  const overdue = stats.overdue
    ? `<p class="tp-sm app-overdue-note" style="margin:12px 0 0">⚠ 未完成的任務中有 ${stats.overdue} 件已逾期</p>` : '';
  return `<div class="app-status-bars">${bars}</div>${overdue}`;
}

// 每週完成數長條圖：最近幾週，每週從星期一開始；滑鼠移到長條上會顯示該週日期與數量。
// width 傳入實際寬度，手機上文字才不會跟著縮小。
export function weeklyChart(weekly, width = 560) {
  const top = 24;
  const base = 160;
  const left = 32;
  const max = Math.max(2, ...weekly.map(week => week.completed));
  const ceiling = Math.ceil(max / 2) * 2; // 取偶數，讓中間的格線是整數
  const slot = (width - left) / weekly.length;
  const barWidth = Math.min(32, slot * 0.55);
  const y = value => base - ((base - top) * value) / ceiling;
  const grid = [0, ceiling / 2, ceiling].map(value => `
    <line x1="${left}" x2="${width}" y1="${y(value)}" y2="${y(value)}" class="c-line"/>
    <text x="${left - 8}" y="${y(value) + 4}" text-anchor="end" class="c-muted" style="font:12px var(--font-num)">${value}</text>`).join('');
  const bars = weekly.map((week, index) => {
    const x = left + slot * index + (slot - barWidth) / 2;
    const center = x + barWidth / 2;
    const height = base - y(week.completed);
    const label = `${formatDate(week.start, true)}–${formatDate(week.end, true)}：完成 ${week.completed} 件`;
    const current = index === weekly.length - 1;
    return `<g class="app-bar" tabindex="0" aria-label="${label}"><title>${label}</title>
      <rect x="${x - 8}" y="${top}" width="${barWidth + 16}" height="${base - top + 28}" fill="transparent"/>
      ${height > 0 ? `<path d="${roundedTop(x, y(week.completed), barWidth, height)}" class="c-done"/>` : ''}
      <text x="${center}" y="${y(week.completed) - 6}" text-anchor="middle" class="c-ink" style="font:600 12px var(--font-num)">${week.completed}</text>
      <text x="${center}" y="${base + 20}" text-anchor="middle" class="c-muted" style="font-size:12px${current ? ';font-weight:600' : ''}">${current ? '本週' : formatDate(week.start, true)}</text></g>`;
  }).join('');
  const summary = weekly.map(week => `${formatDate(week.start, true)} 起 ${week.completed} 件`).join('、');
  return `<svg width="100%" height="190" viewBox="0 0 ${width} 190" role="img" aria-label="每週完成數：${summary}">${grid}${bars}</svg>`;
}

// 只有上方兩角是圓角、底部貼齊基準線的長條。
function roundedTop(x, y, width, height) {
  const r = Math.min(4, height, width / 2);
  return `M${x},${y + height} V${y + r} Q${x},${y} ${x + r},${y} H${x + width - r} Q${x + width},${y} ${x + width},${y + r} V${y + height} Z`;
}

// 各目標進度：目標名稱、進度條與完成數，點擊進入目標詳情。
export function goalProgressList(goals) {
  if (!goals.length) return '<p class="tp-sm tp-muted" style="margin:0">還沒有目標。</p>';
  return `<div class="app-goal-progress">${goals.map(goal => `
    <a class="app-goal-progress__item" href="goal-detail.html?id=${goal.id}">
      <div class="tp-row" style="justify-content:space-between;flex-wrap:nowrap;gap:12px">
        <span class="tp-sm app-goal-progress__title">${escapeHtml(goal.title)}</span>
        <span class="tp-sm app-num">${goal.completed} / ${goal.total} · ${goal.percent}%</span></div>
      <div class="tp-bar"><i style="width:${goal.percent}%"></i></div>
      ${goal.overdue ? `<span class="tp-cap app-overdue-note">${goal.overdue} 個任務逾期</span>` : ''}
    </a>`).join('')}</div>`;
}
