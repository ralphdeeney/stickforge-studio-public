const $ = (id) => document.getElementById(id);
const editor = ['title', 'script', 'duration', 'style', 'voice', 'pace'];
const example = {
  title: 'Why ice floats',
  script: [
    'Drop an ice cube into your drink. It floats, even though most solids sink in their own liquid. What makes water different?',
    'The answer is space. In liquid water, the molecules move and jostle past each other. They can squeeze into a fairly small volume.',
    'When water freezes, its molecules settle into an orderly pattern. That pattern leaves more open space between them.',
    'Take the same amount of water before and after freezing. It has the same mass, but the ice takes up more room. That makes ice less dense than water.',
    'That is why ice rises to the surface. The same trick lets a lake freeze from the top, leaving liquid water underneath.'
  ].join('\n\n')
};
let outputs = [];
let currentOutput;
let rendering = false;
let voiceNames = {};
let defaultVoice;

function saved(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

function save(key, value) {
  try { localStorage.setItem(key, value); } catch { /* The editor still works without storage. */ }
}

function message(id, content, error = false) {
  $(id).textContent = content;
  $(id).dataset.error = error;
}

async function api(path, body) {
  const options = body ? { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body) } : {};
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'The request failed.');
  return result;
}

function updateEditor() {
  const count = $('script').value.match(/[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*/gu)?.length || 0;
  const duration = Number($('duration').value);
  $('word-count').textContent = count + (count === 1 ? ' word' : ' words');
  $('pacing-tip').textContent = `Aim for ${Math.round(duration * 1.9)}–${Math.round(duration * 2.6)} words`;
  const state = Object.fromEntries(editor.map((key) => [key, $(key).value]));
  save('stickforge-editor', JSON.stringify({...state, defaultVoice}));
  updateButtons();
}

function updateButtons() {
  const ready = $('title').value.trim() && $('script').value.trim() && !rendering && $('voice').value;
  $('render').disabled = !ready;
  $('narrate').disabled = !ready || !$('approve').checked;
}

function loadExample() {
  $('title').value = example.title;
  $('script').value = example.script;
  $('duration').value = '45';
  $('style').value = 'workshop';
  updateEditor();
}

function outputDetails(output) {
  const kind = output.full_render ? 'Full render' : 'Storyboard';
  const voice = output.narrated ? (voiceNames[output.voice] || 'Narrated') : 'No narration';
  return `${Math.round(output.duration * 10) / 10} seconds · ${kind} · ${voice}`;
}

function showOutput(output) {
  currentOutput = output.id;
  save('stickforge-output', output.id);
  const player = $('video');
  player.poster = output.poster;
  player.src = output.video;
  player.load();
  $('download').href = output.video;
  $('download').download = `${output.title.replace(/[^a-zA-Z0-9 ]/g, '').trim().replaceAll(' ', '-').toLowerCase() || 'stickforge'}.mp4`;
  $('output-title').textContent = output.title;
  $('output-detail').textContent = outputDetails(output);
  for (const button of $('outputs').children) {
    button.setAttribute('aria-current', String(button.dataset.output === currentOutput));
  }
}

async function refreshLibrary() {
  const data = await api('/api/library');
  outputs = data.outputs;
  voiceNames = data.voices;
  const container = $('outputs');
  container.replaceChildren();
  for (const output of outputs) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'output';
    button.dataset.output = output.id;
    button.setAttribute('aria-current', String(output.id === currentOutput));
    const image = document.createElement('img');
    image.src = output.poster;
    image.alt = '';
    const info = document.createElement('span');
    const title = document.createElement('strong');
    title.textContent = output.title;
    const detail = document.createElement('small');
    detail.textContent = outputDetails(output);
    info.append(title, detail);
    button.append(image, info);
    button.addEventListener('click', () => showOutput(output));
    container.append(button);
  }
  return data;
}

async function submitDraft(event) {
  event.preventDefault();
  const topic = $('topic').value.trim();
  if (!topic) {
    message('draft-status', 'Enter a topic or idea.', true);
    $('topic').focus();
    return;
  }
  $('generate').disabled = true;
  message('draft-status', 'Writing a draft with Codex…');
  try {
    const draft = await api('/api/draft', {topic, duration: Number($('duration').value), tone: $('tone').value});
    $('title').value = draft.title;
    $('script').value = draft.script;
    message('draft-status', 'Draft added to the editor.');
    updateEditor();
  } catch (error) {
    message('draft-status', error.message, true);
  } finally {
    $('generate').disabled = false;
  }
}

async function followRender(id) {
  rendering = true;
  updateButtons();
  try {
    for (;;) {
      const job = await api(`/api/render/${id}`);
      message('render-status', job.message, job.state === 'failed');
      if (job.state === 'complete') {
        await refreshLibrary();
        showOutput(job);
        break;
      }
      if (job.state === 'failed') break;
      await new Promise((resolve) => setTimeout(resolve, 1800));
    }
    save('stickforge-active', '');
  } catch (error) {
    message('render-status', error.message, true);
  } finally {
    rendering = false;
    updateButtons();
  }
}

async function startRender(narrated) {
  rendering = true;
  updateButtons();
  message('render-status', 'Starting preview…');
  try {
    const job = await api('/api/render', {
      title: $('title').value.trim(), script: $('script').value,
      duration: Number($('duration').value), style: $('style').value,
      voice: $('voice').value, pace: $('pace').value, narrated, credit_approved: $('approve').checked
    });
    $('approve').checked = false;
    save('stickforge-active', job.id);
    await followRender(job.id);
  } catch (error) {
    message('render-status', error.message, true);
    rendering = false;
    updateButtons();
  }
}

async function start() {
  for (const control of editor) $(control).addEventListener('input', updateEditor);
  $('approve').addEventListener('change', updateButtons);
  $('example').addEventListener('click', loadExample);
  $('draft-form').addEventListener('submit', submitDraft);
  $('render').addEventListener('click', () => startRender(false));
  $('narrate').addEventListener('click', () => startRender(true));
  for (const button of document.querySelectorAll('[data-mode]')) {
    button.addEventListener('click', () => {
      for (const option of document.querySelectorAll('[data-mode]')) {
        option.setAttribute('aria-pressed', String(option === button));
      }
      $('draft-form').hidden = button.dataset.mode !== 'draft';
      if (!$('draft-form').hidden) $('topic').focus();
    });
  }
  $('render').disabled = true;
  try {
    const data = await refreshLibrary();
    defaultVoice = data.default_voice;
    let state = null;
    try { state = JSON.parse(saved('stickforge-editor')); } catch { /* Use the example. */ }
    for (const [model, label] of Object.entries(voiceNames)) {
      const option = document.createElement('option');
      option.value = model;
      option.textContent = label;
      $('voice').append(option);
    }
    const previousDefault = state?.defaultVoice ?? 'aura-2-thalia-en';
    $('voice').value = voiceNames[state?.voice] && state.voice !== previousDefault ? state.voice : defaultVoice;
    if (!$('voice').value) $('voice').selectedIndex = 0;
    if (state) {
      for (const control of editor.filter((key) => key !== 'voice')) {
        if (typeof state[control] === 'string') $(control).value = state[control];
      }
      updateEditor();
    } else {
      loadExample();
    }
    const initial = outputs.find((output) => output.id === saved('stickforge-output')) ??
      outputs.find((output) => output.full_render && output.voice === defaultVoice) ?? outputs[0];
    if (initial) showOutput(initial);
    const active = saved('stickforge-active');
    if (active) followRender(active);
  } catch (error) {
    message('render-status', error.message, true);
  }
}

start();
