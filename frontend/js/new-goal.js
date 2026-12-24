// 新增目標：手動建立目標，或請 AI 拆解成任務草稿（第七週），草稿到預覽頁確認後才儲存（第八週）。
// AI 拆解時一邊產生一邊顯示任務（串流），不用盯著轉圈圈等到最後。
import {
  PRIORITY, api, daysUntil, errorMessage, escapeHtml, formatDate, readForm, saveDraft, showToast, todayISO,
} from './api.js?v=2';

const form = document.getElementById('goal-form');
const titleInput = form.elements.title;
const titleError = document.getElementById('title-error');
const aiButton = document.getElementById('ai-button');
const buttons = form.querySelectorAll('button');
const live = document.getElementById('ai-live');
const liveStatus = document.getElementById('ai-live-status').lastElementChild;
const liveTime = document.getElementById('ai-live-time');
const liveList = document.getElementById('ai-live-list');

function checkTitle() {
  if (titleInput.value.trim()) return true;
  titleInput.classList.add('tp-input--error');
  titleError.hidden = false;
  titleInput.focus();
  return false;
}

function setBusy(busy) {
  buttons.forEach(button => { button.disabled = busy; });
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  if (!checkTitle()) return;
  setBusy(true);
  try {
    const goal = await api('/goals', { method: 'POST', body: readForm(form) });
    location.href = `goal-detail.html?id=${goal.id}`;
  } catch (error) {
    showToast(error.message, 'error');
    setBusy(false);
  }
});

// 完成日期不能選過去；選今天或明天時提醒，否則 AI 只能把任務壓縮在很短的時間內。
const dateInput = form.elements.target_date;
const dateHint = document.getElementById('date-hint');
dateInput.min = todayISO();
function checkDate() {
  const days = dateInput.value ? daysUntil(dateInput.value) : null;
  dateHint.hidden = days === null || days > 1;
  if (days !== null && days < 0) dateHint.textContent = '完成日期已經過了，請重新選擇。';
  else if (days !== null && days <= 1) dateHint.textContent = `完成日期是${days === 0 ? '今天' : '明天'}，可用時間很少，確定嗎？`;
}
dateInput.addEventListener('input', checkDate);
form.addEventListener('reset', () => setTimeout(checkDate));

titleInput.addEventListener('input', () => {
  titleInput.classList.remove('tp-input--error');
  titleError.hidden = true;
});

// 讀取串流回應：每一行是一個 JSON 事件，收到就交給 onEvent。
async function streamPlan(goal, onEvent) {
  let response;
  try {
    response = await fetch('/api/ai/plan/stream', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(goal),
    });
  } catch {
    throw new Error('無法連線到伺服器，請確認後端已啟動。');
  }
  if (!response.ok) {
    throw new Error(errorMessage(response.status, await response.json().catch(() => null)));
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    const lines = buffer.split('\n');
    buffer = lines.pop();
    lines.filter(line => line.trim()).forEach(line => onEvent(JSON.parse(line)));
  }
  if (buffer.trim()) onEvent(JSON.parse(buffer));
}

function showLiveTask(task) {
  const meta = [PRIORITY[task.priority]?.label + '優先',
    task.due_date && formatDate(task.due_date, true),
    task.estimated_minutes && `${task.estimated_minutes} 分鐘`].filter(Boolean).join(' · ');
  liveList.insertAdjacentHTML('beforeend',
    `<li class="app-live__item"><span class="app-live__title">${escapeHtml(task.title)}</span>` +
    `<span class="app-live__meta">${escapeHtml(meta)}</span></li>`);
}

aiButton.addEventListener('click', async () => {
  if (!checkTitle()) return;
  const goal = readForm(form);
  const label = aiButton.innerHTML;
  setBusy(true);
  aiButton.innerHTML = '<span class="tp-ai-dot"></span>AI 拆解中…';
  live.hidden = false;
  live.classList.remove('app-live--done');
  liveList.innerHTML = '';
  liveStatus.textContent = 'AI 準備中…';
  const started = Date.now();
  const timer = setInterval(() => { liveTime.textContent = `${Math.round((Date.now() - started) / 1000)} 秒`; }, 250);
  let modelName = '';
  let finished = null;
  try {
    await streamPlan(goal, event => {
      if (event.type === 'model') {
        liveList.innerHTML = '';
        liveStatus.textContent = modelName
          ? `${modelName} 忙碌中，改用 ${event.model_name} 重新拆解…`
          : `${event.model_name} 正在拆解任務…`;
        modelName = event.model_name;
      } else if (event.type === 'task') {
        showLiveTask(event.task);
        liveStatus.textContent = `${modelName} 已拆出 ${liveList.children.length} 個任務…`;
      } else if (event.type === 'done') {
        finished = event.plan;
      } else if (event.type === 'error') {
        throw new Error(event.detail);
      }
    });
    if (!finished) throw new Error('AI 回應中斷，請再試一次。');
    clearInterval(timer);
    live.classList.add('app-live--done');
    liveStatus.textContent = `完成！共 ${finished.tasks.length} 個任務，正在開啟預覽…`;
    saveDraft({ goal, plan: finished });
    setTimeout(() => { location.href = 'ai-preview.html'; }, 900);
  } catch (error) {
    clearInterval(timer);
    live.hidden = true;
    showToast(error.message, 'error');
    aiButton.innerHTML = label;
    setBusy(false);
  }
});
