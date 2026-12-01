// 新增目標：手動建立目標，或請 AI 拆解成任務草稿（第七週），草稿到預覽頁確認後才儲存（第八週）。
import { api, readForm, saveDraft, showToast } from './api.js';

const form = document.getElementById('goal-form');
const titleInput = form.elements.title;
const titleError = document.getElementById('title-error');
const aiButton = document.getElementById('ai-button');
const buttons = form.querySelectorAll('button');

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

titleInput.addEventListener('input', () => {
  titleInput.classList.remove('tp-input--error');
  titleError.hidden = true;
});

aiButton.addEventListener('click', async () => {
  if (!checkTitle()) return;
  const goal = readForm(form);
  const label = aiButton.innerHTML;
  setBusy(true);
  aiButton.innerHTML = '<span class="tp-ai-dot"></span>AI 拆解中，忙碌時可能需要 1 分鐘…';
  try {
    const plan = await api('/ai/plan', { method: 'POST', body: goal });
    saveDraft({ goal, plan });
    location.href = 'ai-preview.html';
  } catch (error) {
    showToast(error.message, 'error');
    aiButton.innerHTML = label;
    setBusy(false);
  }
});
