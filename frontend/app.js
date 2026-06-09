// ============================================================
// SkinAI Bangladesh — Full Application JavaScript
// ============================================================

// ===== Toast =====
function showToast(msg, type) {
  type = type || 'info';
  var c = document.getElementById('toastContainer');
  if (!c) return;
  var t = document.createElement('div');
  t.className = 'toast ' + type;
  t.textContent = msg;
  c.appendChild(t);
  setTimeout(function() { t.style.opacity = '0'; setTimeout(function() { t.remove(); }, 300); }, 3000);
}

// ===== DOM Refs =====
function $(id) { return document.getElementById(id); }
var heroScreen  = $('heroScreen');
var mainArea    = $('mainArea');
var statusText  = $('statusText');
var statusDot   = document.querySelector('.status-dot');

function setStatus(text, cls) {
  if (statusText) statusText.textContent = text;
  if (statusDot)  statusDot.className = 'status-dot ' + (cls || 'idle');
}

// ===== Theme Toggle =====
var themeToggle  = $('themeToggle');
var themeIcon    = $('themeIcon');
var currentTheme = localStorage.getItem('skinai-theme') || 'dark';
document.documentElement.setAttribute('data-theme', currentTheme);
if (themeIcon) themeIcon.className = 'fas fa-' + (currentTheme === 'dark' ? 'moon' : 'sun');
if (themeToggle) {
  themeToggle.addEventListener('click', function() {
    var next = currentTheme === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('skinai-theme', next);
    currentTheme = next;
    if (themeIcon) themeIcon.className = 'fas fa-' + (next === 'dark' ? 'moon' : 'sun');
  });
}

// ===== Back to Home =====
var backBtn = $('backToHome');
if (backBtn) {
  backBtn.addEventListener('click', function() {
    if (heroScreen) heroScreen.style.display = '';
    if (mainArea)   mainArea.style.display = 'none';
    window.scrollTo(0, 0);
  });
}

// ===== Navigation =====
function scrollToDiagnosis() {
  if (heroScreen) heroScreen.style.display = 'none';
  if (mainArea)   mainArea.style.display = 'flex';
  switchTab('diagnosis');
}

function switchTab(tabId) {
  document.querySelectorAll('.tab-panel').forEach(function(p) { p.classList.remove('active'); });
  var target = $('tab-' + tabId);
  if (target) target.classList.add('active');
  document.querySelectorAll('.tab-btn').forEach(function(b) {
    b.classList.remove('active');
    if (b.getAttribute('data-tab') === tabId) b.classList.add('active');
  });
  if (heroScreen) heroScreen.style.display = 'none';
  if (mainArea)   mainArea.style.display = 'flex';
}

document.querySelectorAll('.tab-btn').forEach(function(btn) {
  btn.addEventListener('click', function() {
    var t = btn.getAttribute('data-tab');
    if (t) switchTab(t);
  });
});

// ===== Nav Scroll Effect =====
var heroNav = document.querySelector('.hero-nav');
if (heroNav) {
  window.addEventListener('scroll', function() {
    heroNav.classList.toggle('scrolled', window.scrollY > 50);
  });
}

// ===== Hamburger =====
var hamburger = $('hamburger');
if (hamburger) {
  hamburger.addEventListener('click', function() {
    var nav = document.querySelector('.nav-actions');
    if (!nav) return;
    if (nav.style.display === 'flex') {
      nav.removeAttribute('style');
    } else {
      Object.assign(nav.style, {
        display: 'flex', flexDirection: 'column', position: 'absolute',
        top: '100%', right: '0', background: 'var(--glass-bg)',
        backdropFilter: 'blur(16px)', borderRadius: 'var(--r-md)',
        padding: '12px', border: '1px solid var(--glass-border)', zIndex: '200'
      });
    }
  });
}

window.addEventListener('resize', function() {
  if (window.innerWidth > 768) {
    var nav = document.querySelector('.nav-actions');
    if (nav) nav.removeAttribute('style');
  }
});

// ============================================================
// VOICE RECORDING
// ============================================================
var recordBtn        = $('recordBtn');
var recordLabel      = $('recordLabel');
var recordStatus     = $('recordStatus');
var recordingPlayback = $('recordingPlayback');
var audioInput       = $('audioInput');
var transcript       = $('transcript');

var mediaRecorder = null;
var audioChunks   = [];
var isRecording   = false;

if (recordBtn) {
  recordBtn.addEventListener('click', function() {
    isRecording ? stopRecording() : startRecording();
  });
}

function startRecording() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    showToast('Recording not supported in this browser', 'error');
    return;
  }
  navigator.mediaDevices.getUserMedia({ audio: true }).then(function(stream) {
    mediaRecorder = new MediaRecorder(stream);
    audioChunks   = [];
    mediaRecorder.ondataavailable = function(e) { if (e.data.size > 0) audioChunks.push(e.data); };
    mediaRecorder.onstop = function() {
      var blob = new Blob(audioChunks, { type: 'audio/webm' });
      var url  = URL.createObjectURL(blob);
      if (recordingPlayback) { recordingPlayback.src = url; recordingPlayback.hidden = false; }
      stream.getTracks().forEach(function(t) { t.stop(); });
      if (recordStatus) recordStatus.textContent = 'Recording saved (' + (blob.size / 1024).toFixed(1) + ' KB)';
      uploadAudio(blob);
    };
    mediaRecorder.start();
    isRecording = true;
    if (recordLabel) recordLabel.textContent = 'Stop';
    if (recordBtn)   recordBtn.style.borderColor = 'var(--c-red)';
    if (recordStatus) recordStatus.textContent = 'Recording...';
    setStatus('Recording', 'processing');
  }).catch(function(err) {
    showToast('Microphone access denied: ' + err.message, 'error');
  });
}

function stopRecording() {
  if (mediaRecorder && mediaRecorder.state !== 'inactive') {
    mediaRecorder.stop();
    isRecording = false;
    if (recordLabel) recordLabel.textContent = 'Record';
    if (recordBtn)   recordBtn.style.borderColor = '';
    setStatus('Ready', 'idle');
  }
}

function uploadAudio(blob) {
  var fd = new FormData();
  fd.append('audio', blob, 'recording.webm');
  fd.append('language', 'bn');
  fetch('/api/transcribe', { method: 'POST', body: fd })
    .then(function(r) { return r.json(); })
    .then(function(data) {
      if (data.transcript && transcript) transcript.value = data.transcript;
      showToast('Transcription complete', 'success');
    })
    .catch(function() { showToast('Transcription failed (offline mode)', 'info'); });
}

if (audioInput) {
  audioInput.addEventListener('change', function() {
    var file = audioInput.files[0];
    if (!file) return;
    var fd = new FormData();
    fd.append('audio', file);
    fd.append('language', 'bn');
    if (recordStatus) recordStatus.textContent = 'Uploading audio...';
    fetch('/api/transcribe', { method: 'POST', body: fd })
      .then(function(r) { return r.json(); })
      .then(function(data) {
        if (data.transcript && transcript) transcript.value = data.transcript;
        showToast('Audio transcribed', 'success');
      })
      .catch(function() { showToast('Transcription failed', 'error'); });
  });
}

var transcribeBtn = $('transcribeBtn');
if (transcribeBtn) {
  transcribeBtn.addEventListener('click', function() {
    if (transcript && transcript.value.trim()) {
      showToast('Transcript already has text', 'info');
    } else {
      showToast('Please record or upload audio first', 'info');
    }
  });
}

var extractHistoryBtn = $('extractHistoryBtn');
if (extractHistoryBtn) {
  extractHistoryBtn.addEventListener('click', function() {
    var text = transcript ? transcript.value : '';
    if (!text.trim()) { showToast('Please enter or generate a transcript first', 'info'); return; }
    setStatus('Extracting', 'processing');
    fetch('/api/history/extract', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ transcript: text })
    }).then(function(r) { return r.json(); }).then(function(data) {
      fillHistoryFields(data);
      setStatus('Ready', 'success');
      showToast('History extracted', 'success');
    }).catch(function() { setStatus('Ready', 'idle'); showToast('Extraction failed', 'error'); });
  });
}

function fillHistoryFields(data) {
  var fields = ['patient_name','patient_age','affected_area','duration','progression','previous_treatment'];
  fields.forEach(function(f) {
    var el = $(f);
    if (el && data[f] && typeof data[f] === 'string' && !el.value) el.value = data[f];
  });
  if (data.chief_complaint) { var cc = $('chief_complaint'); if (cc && !cc.value) cc.value = data.chief_complaint; }
  var sym = $('symptoms');
  if (sym && data.symptoms && !sym.value) {
    sym.value = Array.isArray(data.symptoms) ? data.symptoms.join(', ') : data.symptoms;
  }
}

// ============================================================
// GLOBAL SESSION STATE — shared by Analyze, Chat, PDF
// ============================================================
var _sessionData = {};   // populated after every diagnosis (real or demo)

function _buildSessionData(pred, tier, history, transcript_val) {
  var p = pred  || {};
  var t = tier  || {};
  var h = history || {};
  _sessionData = {
    disease_class:   p.disease    || '',
    confidence:      p.confidence || 0,
    top2:            p.top2       || [],
    tier:            t.tier       || 0,
    urgency_label:   t.urgency_label || '',
    action:          t.action     || '',
    facility:        t.facility   || '',
    bengali_text:    t.bengali_text || '',
    transcript:      transcript_val || '',
    patient_name:    h.patient_name    || ($('patient_name')    ? $('patient_name').value    : ''),
    patient_age:     h.patient_age     || ($('patient_age')     ? $('patient_age').value     : ''),
    chief_complaint: h.chief_complaint || ($('chief_complaint') ? $('chief_complaint').value : ''),
    affected_area:   h.affected_area   || ($('affected_area')   ? $('affected_area').value   : ''),
    duration:        h.duration        || ($('duration')        ? $('duration').value        : ''),
    progression:     h.progression     || ($('progression')     ? $('progression').value     : ''),
    previous_treatment: h.previous_treatment || ($('previous_treatment') ? $('previous_treatment').value : ''),
    symptoms:        Array.isArray(h.symptoms) ? h.symptoms.join(', ') : (h.symptoms || ($('symptoms') ? $('symptoms').value : '')),
    hospital_name:    '',
    hospital_address: '',
  };
  // Update chat context banner
  _updateChatContextBanner();
}

// Compose the diagnosis context string sent to the RAG/Gemini endpoint.
// Primary disease first (so graph extraction picks it), confidence %, then the
// differential (top2[1]) only when it clears the 0.15 differential threshold.
function _buildDiseaseContext() {
  if (!_sessionData.disease_class) return '';
  var ctx = _sessionData.disease_class +
    ' (' + Math.round((_sessionData.confidence || 0) * 100) + '% confidence)';
  var top2 = _sessionData.top2 || [];
  if (top2.length > 1 && top2[1] && (top2[1].confidence || 0) > 0.15) {
    ctx += '; differential: ' + top2[1].disease +
      ' (' + Math.round(top2[1].confidence * 100) + '%)';
  }
  return ctx;
}

function _updateChatContextBanner() {
  var banner = $('chatContextBanner');
  if (!banner) return;
  if (_sessionData.disease_class) {
    banner.style.display = '';
    banner.innerHTML = '<i class="fas fa-stethoscope"></i> Answering in context of: <strong>' +
      escapeHtml(_sessionData.disease_class) + '</strong> (' +
      Math.round((_sessionData.confidence || 0) * 100) + '% confidence)' +
      ' &nbsp;<span style="color:var(--c-text-3);font-size:0.75rem;">Tier ' + (_sessionData.tier || 0) + '</span>';
  } else {
    banner.style.display = 'none';
  }
}

// ============================================================
// IMAGE UPLOAD
// ============================================================
var imageDropZone  = $('imageDropZone');
var imageInput     = $('imageInput');
var imagePreviewDiv = $('imagePreview');
var previewImg     = $('previewImg');
var removeImageBtn = $('removeImage');
var analyzeBtn     = $('analyzeBtn');
var demoLoadBtn    = $('demoBtn');
var resultsCard    = $('resultsCard');
var analysisResult = $('analysisResult');

var currentImageFile = null;

if (imageDropZone) {
  imageDropZone.addEventListener('click', function() { if (imageInput) imageInput.click(); });
  imageDropZone.addEventListener('dragover', function(e) { e.preventDefault(); imageDropZone.classList.add('dragover'); });
  imageDropZone.addEventListener('dragleave', function() { imageDropZone.classList.remove('dragover'); });
  imageDropZone.addEventListener('drop', function(e) {
    e.preventDefault();
    imageDropZone.classList.remove('dragover');
    if (e.dataTransfer.files && e.dataTransfer.files[0]) handleImageFile(e.dataTransfer.files[0]);
  });
}

if (imageInput) {
  imageInput.addEventListener('change', function() {
    if (imageInput.files && imageInput.files[0]) handleImageFile(imageInput.files[0]);
  });
}

function handleImageFile(file) {
  if (!file.type.startsWith('image/')) { showToast('Please select an image file', 'error'); return; }
  if (file.size > 10 * 1024 * 1024) { showToast('Image too large (max 10MB)', 'error'); return; }
  currentImageFile = file;
  var reader = new FileReader();
  reader.onload = function(e) {
    if (previewImg)     previewImg.src = e.target.result;
    if (imagePreviewDiv) imagePreviewDiv.hidden = false;
    if (imageDropZone)  imageDropZone.style.display = 'none';
  };
  reader.readAsDataURL(file);
}

if (removeImageBtn) {
  removeImageBtn.addEventListener('click', function() {
    currentImageFile = null;
    if (imagePreviewDiv) imagePreviewDiv.hidden = true;
    if (imageDropZone)  imageDropZone.style.display = '';
    if (imageInput)     imageInput.value = '';
  });
}

// ===== Demo Strip Buttons =====
document.querySelectorAll('.demo-btn').forEach(function(btn) {
  btn.addEventListener('click', function() {
    loadDemoCase(btn.getAttribute('data-case'));
  });
});

// ===== "Load Demo" button inside the image card =====
if (demoLoadBtn) {
  demoLoadBtn.addEventListener('click', function() {
    loadDemoCase('tier2');
  });
}

var DEMO_CASES = {
  normal: {
    disease: 'Healthy Skin — No Significant Findings', confidence: 0.95, tier: 0,
    symptoms: ['no abnormalities'], bodyParts: [],
    urgency: 'Healthy — No Issue',
    action: 'No medical attention needed. Maintain regular skincare routine.',
    history: { patient_name: 'Nasreen (Demo)', patient_age: '26', chief_complaint: 'Routine skin check', affected_area: 'Palm', duration: '—', progression: 'No change', previous_treatment: 'None', symptoms: 'none' }
  },
  tier1: {
    disease: 'Atopic Dermatitis (Eczema)', confidence: 0.87, tier: 1,
    symptoms: ['itching', 'redness', 'dry skin'], bodyParts: ['arms', 'legs'],
    urgency: 'Low Urgency — Monitor',
    action: 'Use moisturizer and mild soap. Monitor for 1 week. Consult pharmacist if no improvement.',
    history: { patient_name: 'Sumaiya (Demo)', patient_age: '22', chief_complaint: 'Itching and dry patches on arms', affected_area: 'Arms, knees', duration: '3 weeks', progression: 'Slowly worsening', previous_treatment: 'Basic lotion', symptoms: 'itching, redness, dry patches' }
  },
  tier2: {
    disease: 'Fungal Infection (Tinea Corporis)', confidence: 0.82, tier: 2,
    symptoms: ['ring-shaped rash', 'itching', 'scaling'], bodyParts: ['chest', 'back', 'abdomen'],
    urgency: 'Routine — Consult Doctor',
    action: 'Visit Upazila Health Complex within 48 hours. Avoid scratching affected area.',
    history: { patient_name: 'Karim (Demo)', patient_age: '28', chief_complaint: 'Circular rash on arm', affected_area: 'Left arm', duration: '3 days', progression: 'Stable', previous_treatment: 'None', symptoms: 'ringworm, mild itching' }
  },
  tier3: {
    disease: 'Scabies (Suspected — Low Confidence)', confidence: 0.38, tier: 3,
    symptoms: ['intense itching', 'spreading rash', 'fever', 'pain'], bodyParts: ['arms', 'abdomen', 'legs'],
    urgency: 'URGENT — Emergency',
    action: 'Seek emergency care TODAY at District Hospital. জেলা হাসপাতালে আজই যান।',
    history: { patient_name: 'Rahim (Demo)', patient_age: '35', chief_complaint: 'Severe itching all over body', affected_area: 'Arms, abdomen, thighs', duration: '10 days', progression: 'Rapidly spreading', previous_treatment: 'None', symptoms: 'intense itching, spreading rash, skin thickening' }
  }
};

function loadDemoCase(caseType) {
  var demo = DEMO_CASES[caseType] || DEMO_CASES.tier2;

  // Pre-fill patient form
  fillHistoryFields(demo.history);
  Object.keys(demo.history).forEach(function(k) {
    var el = $(k);
    if (el) el.value = demo.history[k] || '';
  });

  // Store for body map / insights
  storedBodyParts = demo.bodyParts || [];
  window._lastDiagnosisData = { graph_body_parts: demo.bodyParts, tier_result: { tier: demo.tier } };

  // Build session state so chat + PDF work immediately
  _buildSessionData(
    { disease: demo.disease, confidence: demo.confidence, top2: [] },
    { tier: demo.tier, urgency_label: demo.urgency, action: demo.action, facility: '', bengali_text: '' },
    demo.history,
    demo.transcript || ''
  );

  // Show result
  if (resultsCard) resultsCard.hidden = false;
  showResult(demo.disease, demo.confidence, demo.tier, demo.urgency, demo.action, demo.symptoms, []);
  updateInsights(demo);
  setStatus('Demo loaded', 'success');
  showToast('Demo case loaded: ' + demo.disease, 'success');
}

// ===== Analyze Button =====
if (analyzeBtn) {
  analyzeBtn.addEventListener('click', function() {
    if (!currentImageFile) {
      showToast('Please upload a skin image first', 'error');
      return;
    }

    setStatus('Analyzing', 'processing');
    analyzeBtn.disabled = true;
    analyzeBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Analyzing...';

    // Show loading message in results card
    if (resultsCard) resultsCard.hidden = false;
    if (analysisResult) analysisResult.innerHTML =
      '<div class="result-placeholder">' +
      '<i class="fas fa-spinner fa-spin" style="font-size:1.8rem;color:var(--c-blue);"></i>' +
      '<p style="margin-top:10px;" id="analyzeMsg">Analyzing image…</p>' +
      '<p style="font-size:0.75rem;color:var(--c-text-3);margin-top:4px;" id="analyzeHint">Usually takes 3–8 seconds.</p>' +
      '</div>';

    var fd = new FormData();
    fd.append('image', currentImageFile);
    if (transcript && transcript.value.trim()) fd.append('transcript', transcript.value.trim());

    var history = {};
    ['patient_name','patient_age','chief_complaint','affected_area','duration','progression','previous_treatment','symptoms'].forEach(function(f) {
      var el = $(f);
      if (el && el.value) history[f] = el.value;
    });
    fd.append('history_json', JSON.stringify(history));

    // Update loading message based on which model is active
    fetch('/health').then(function(r){return r.json();}).then(function(h){
      var msg  = $('analyzeMsg');
      var hint = $('analyzeHint');
      if (h.skinnet_ready) {
        if (msg)  msg.textContent  = 'Analyzing with BD-SkinNet (Swin+CBAM · 92.46% F1)…';
        if (hint) hint.textContent = 'Usually takes 2–4 seconds.';
      } else if (h.skinnet_loading) {
        if (msg)  msg.textContent  = 'Analyzing with Gemini Vision (BD-SkinNet still loading)…';
        if (hint) hint.innerHTML   = 'BD-SkinNet loads in background — check <code>/health</code> for <code>skinnet_ready: true</code>';
      } else {
        if (msg) msg.textContent = 'Analyzing with Gemini Vision AI…';
      }
    }).catch(function(){});

    fetch('/api/diagnose', { method: 'POST', body: fd })
      .then(function(r) {
        if (!r.ok) return r.json().then(function(e) { throw new Error(e.error || ('HTTP ' + r.status)); });
        return r.json();
      })
      .then(function(data) {
        setStatus('Analyzed', 'success');
        analyzeBtn.disabled = false;
        analyzeBtn.innerHTML = '<i class="fas fa-microscope"></i> Analyze Case';

        window._lastDiagnosisData = data;
        if (data.graph_body_parts && data.graph_body_parts.length) storedBodyParts = data.graph_body_parts;

        var p   = data.prediction  || {};
        var t   = data.tier_result || {};
        var syms = [];
        if (data.graph_symptoms) {
          data.graph_symptoms.forEach(function(s) {
            syms.push(typeof s === 'string' ? s : (s.name || s.name_bn || ''));
          });
        }
        if (t.symptoms) syms = syms.concat(t.symptoms);

        // Build global session state for chat + PDF
        _buildSessionData(p, t, data.history || history, transcript ? transcript.value : '');
        if (data.hospitals && data.hospitals.length) {
          _sessionData.hospital_name    = data.hospitals[0].name    || '';
          _sessionData.hospital_address = data.hospitals[0].address || '';
        }

        if (data.history) fillHistoryFields(data.history);
        showResult(p.disease || 'Unknown', p.confidence || 0, t.tier || 0, t.urgency_label || 'N/A', t.action || 'Consult a doctor.', syms, data.hospitals || [], p.reasoning || '');
        updateInsights({ disease: p.disease, tier: t.tier, symptoms: syms, bodyParts: storedBodyParts });
        showToast('Analysis complete — chat and PDF updated', 'success');
      })
      .catch(function(err) {
        setStatus('Ready', 'idle');
        analyzeBtn.disabled = false;
        analyzeBtn.innerHTML = '<i class="fas fa-microscope"></i> Analyze Case';
        if (analysisResult) analysisResult.innerHTML =
          '<div class="result-placeholder" style="color:var(--c-red);">' +
          '<i class="fas fa-exclamation-triangle"></i>' +
          '<p>Analysis failed: ' + escapeHtml(err.message || 'Unknown error') + '</p>' +
          '<p style="font-size:0.75rem;margin-top:6px;">Try the demo buttons above for an instant result.</p>' +
          '</div>';
        showToast('Analysis failed: ' + (err.message || 'check console'), 'error');
      });
  });
}

function escapeHtml(s) {
  if (!s) return '';
  var d = document.createElement('div');
  d.appendChild(document.createTextNode(String(s)));
  return d.innerHTML;
}

function showResult(disease, confidence, tier, urgency, action, symptoms, hospitals, reasoning) {
  if (!analysisResult) return;
  var confPct    = Math.round((confidence || 0) * 100);
  var tierColors = ['var(--c-green)', 'var(--c-green)', 'var(--c-amber)', 'var(--c-red)'];
  var tierIcons  = ['fa-check-circle', 'fa-shield-alt', 'fa-exclamation-triangle', 'fa-bolt'];
  var t          = Math.min(Math.max(tier || 0, 0), 3);
  var color      = tierColors[t];
  var icon       = tierIcons[t];

  var html = '';
  html += '<div class="result-header">';
  html += '  <h2 class="result-title">' + escapeHtml(disease) + '</h2>';
  html += '  <div class="result-confidence">Confidence: <strong>' + confPct + '%</strong></div>';
  html += '</div>';
  html += '<div class="result-conf-bar"><div class="result-conf-fill" style="width:' + confPct + '%;background:' + color + ';"></div></div>';
  html += '<div class="tier-badge tier-' + t + '"><i class="fas ' + icon + '"></i> ' + escapeHtml(urgency) + '</div>';
  if (reasoning) {
    html += '<div style="font-size:0.75rem;color:var(--c-text-3);padding:6px 10px;background:rgba(59,130,246,0.05);border-radius:var(--r-sm);margin-bottom:8px;border:1px solid var(--glass-border);">';
    html += '<i class="fas fa-microscope" style="margin-right:5px;color:var(--c-blue);"></i>' + escapeHtml(reasoning);
    html += '</div>';
  }
  html += '<div class="result-action">' + escapeHtml(action) + '</div>';

  if (symptoms && symptoms.length) {
    html += '<div class="result-section"><div class="result-label">Symptoms</div><div class="inline-row">';
    symptoms.slice(0, 8).forEach(function(s) { html += '<span class="chip">' + escapeHtml(s) + '</span>'; });
    html += '</div></div>';
  }

  if (hospitals && hospitals.length) {
    html += '<div class="result-section"><div class="result-label">Nearby Hospitals</div>';
    hospitals.slice(0, 3).forEach(function(h) {
      html += '<div class="hospital-item">';
      html += '<strong>' + escapeHtml(h.name) + '</strong>';
      html += '<p>' + escapeHtml(h.address);
      if (h.dist_km) html += ' &middot; <strong>' + h.dist_km + ' km</strong>';
      html += '</p></div>';
    });
    html += '</div>';
  }

  html += '<div class="btn-row" style="margin-top:14px;">';
  html += '<button class="btn btn-sm btn-secondary" onclick="switchTab(\'chat\')"><i class="fas fa-comment-dots"></i> Ask AI</button>';
  html += '<button class="btn btn-sm btn-secondary" onclick="switchTab(\'referral\')"><i class="fas fa-file-pdf"></i> Get Referral</button>';
  html += '</div>';

  analysisResult.innerHTML = html;
}

// ============================================================
// AI CHAT
// ============================================================
var questionInput  = $('questionInput');
var askBtn         = $('askBtn');
var chatLog        = $('chatLog');
var streamIndicator = $('streamIndicator');
var clearChatBtn   = $('clearChatBtn');
var suggestionsEl  = $('suggestions');

var chatHistory  = [];
var chatLoading  = false;

// Suggested questions chips
var SUGGESTED_QS = [
  'What is this condition?', 'When should I see a doctor?', 'Is it contagious?',
  'What treatments are available?', 'How to prevent recurrence?', 'সঠিক চিকিৎসা কী?'
];

if (suggestionsEl) {
  SUGGESTED_QS.forEach(function(q) {
    var chip = document.createElement('button');
    chip.className = 'suggestion-chip';
    chip.textContent = q;
    chip.addEventListener('click', function() { askQuestion(q); });
    suggestionsEl.appendChild(chip);
  });
}

function markdownToHtml(text) {
  if (!text) return '';
  var html = text.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  html = html.replace(/```[\s\S]*?```/g, function(m) { return '<pre><code>' + m.slice(3, -3) + '</code></pre>'; });
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  html = html.replace(/^#### (.+)$/gm,'<h4>$1</h4>');
  html = html.replace(/^### (.+)$/gm,'<h3>$1</h3>');
  html = html.replace(/^## (.+)$/gm,'<h2>$1</h2>');
  html = html.replace(/^# (.+)$/gm,'<h1>$1</h1>');
  html = html.replace(/^---$/gm,'<hr>');
  html = html.replace(/\*\*\*(.+?)\*\*\*/g,'<strong><em>$1</em></strong>');
  html = html.replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>');
  html = html.replace(/\*(.+?)\*/g,'<em>$1</em>');
  html = html.replace(/\[([^\]]+)\]\(([^)]+)\)/g, function(_m, text, url) {
    var u = String(url).trim();
    // Block javascript:, data:, vbscript: etc. — only allow safe schemes.
    if (!/^(https?:|mailto:)/i.test(u)) return text;
    // Neutralize quotes so the URL can't break out of the href attribute.
    var safeUrl = u.replace(/"/g, '%22').replace(/'/g, '%27');
    return '<a href="' + safeUrl + '" target="_blank" rel="noopener noreferrer">' + text + '</a>';
  });
  html = html.replace(/^&gt;\s?(.+)$/gm,'<blockquote>$1</blockquote>');
  html = html.replace(/^[\*\-]\s(.+)$/gm,'<li>$1</li>');
  html = html.replace(/(<li>[\s\S]*?<\/li>)/g, function(m) { return '<ul>' + m + '</ul>'; });
  html = html.replace(/^\d+\.\s(.+)$/gm,'<li>$1</li>');
  html = html.split('\n').map(function(line) {
    var l = line.trim();
    if (!l) return '';
    if (/^<(h[1-4]|pre|ul|ol|li|hr|blockquote)/.test(l)) return l;
    return '<p>' + l + '</p>';
  }).join('\n');
  return html;
}

function getTimestamp() {
  var d = new Date();
  return d.getHours().toString().padStart(2,'0') + ':' + d.getMinutes().toString().padStart(2,'0');
}

function addMessage(role, content) {
  if (!chatLog) return;
  var empty = chatLog.querySelector('.chat-empty');
  if (empty) empty.remove();

  var wrap   = document.createElement('div');
  wrap.className = 'msg ' + role;

  var sender = document.createElement('div');
  sender.className = 'msg-sender';
  var avatar = document.createElement('span');
  avatar.className = 'msg-avatar';
  avatar.innerHTML = role === 'user' ? '<i class="fas fa-user"></i>' : '<i class="fas fa-robot"></i>';
  var name = document.createElement('span');
  name.className = 'msg-name';
  name.textContent = role === 'user' ? 'You' : 'SkinAI';
  sender.appendChild(avatar);
  sender.appendChild(name);

  var bubble = document.createElement('div');
  bubble.className = 'msg-bubble';
  bubble.innerHTML = (role === 'assistant') ? markdownToHtml(content) : escapeHtml(content);

  if (role === 'assistant') {
    var copyBtn = document.createElement('button');
    copyBtn.className = 'msg-copy-btn';
    copyBtn.innerHTML = '<i class="fas fa-copy"></i>';
    copyBtn.title = 'Copy';
    copyBtn.addEventListener('click', function() {
      navigator.clipboard && navigator.clipboard.writeText(content).then(function() { showToast('Copied', 'success'); });
    });
    bubble.appendChild(copyBtn);
  }

  var time = document.createElement('div');
  time.className = 'msg-time';
  time.textContent = getTimestamp();

  wrap.appendChild(sender);
  wrap.appendChild(bubble);
  wrap.appendChild(time);
  chatLog.appendChild(wrap);
  chatLog.scrollTop = chatLog.scrollHeight;
}

function showStreamIndicator(show) {
  if (streamIndicator) streamIndicator.hidden = !show;
  if (chatLog && show) chatLog.scrollTop = chatLog.scrollHeight;
}

if (questionInput) {
  questionInput.addEventListener('input', function() {
    questionInput.style.height = 'auto';
    questionInput.style.height = Math.min(questionInput.scrollHeight, 120) + 'px';
  });
  questionInput.addEventListener('keydown', function(e) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendChat(); }
  });
}

if (askBtn) {
  askBtn.addEventListener('click', sendChat);
}

function sendChat() {
  var q = questionInput ? questionInput.value.trim() : '';
  if (!q || chatLoading) { if (!q) showToast('Please enter a question', 'info'); return; }
  askQuestion(q);
}

function askQuestion(question) {
  if (chatLoading) return;
  chatLoading = true;
  addMessage('user', question);
  if (questionInput) { questionInput.value = ''; questionInput.style.height = 'auto'; }
  if (askBtn) { askBtn.disabled = true; askBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i>'; }
  showStreamIndicator(true);
  setStatus('Thinking...', 'processing');

  fetch('/api/rag/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      question: question,
      history: chatHistory.slice(-10),
      disease_context: _buildDiseaseContext()
    })
  }).then(function(r) { return r.json(); }).then(function(data) {
    showStreamIndicator(false);
    setStatus('Ready', 'idle');
    var answer = data.answer || "I'm not sure. Please consult a dermatologist.";
    setTimeout(function() { addMessage('assistant', answer); }, 200);
    chatHistory.push({ q: question, a: answer });
  }).catch(function() {
    showStreamIndicator(false);
    setStatus('Ready', 'idle');
    addMessage('assistant', 'Sorry, I encountered an error. Please try again.');
  }).finally(function() {
    chatLoading = false;
    if (askBtn) { askBtn.disabled = false; askBtn.innerHTML = '<i class="fas fa-paper-plane"></i>'; }
  });
}

if (clearChatBtn) {
  clearChatBtn.addEventListener('click', function() {
    chatHistory = [];
    if (chatLog) {
      chatLog.innerHTML = '';
      var empty = document.createElement('div');
      empty.className = 'chat-empty';
      empty.innerHTML = '<div class="chat-empty-icon"><i class="fas fa-comment-dots"></i></div><p class="chat-empty-text">Ask a clinical question</p><p class="chat-empty-hint">Powered by Gemini 2.5 Flash with CDC, WHO &amp; DGHS knowledge</p>';
      chatLog.appendChild(empty);
    }
    showToast('Chat cleared', 'info');
  });
}

// ============================================================
// REFERRAL / HOSPITAL FINDER
// ============================================================
var downloadReferralBtn  = $('downloadReferralBtn');
var demoConsultationBtn  = $('demoConsultationBtn');
var districtInput        = $('districtInput');
var findHospitalsBtn     = $('findHospitalsBtn');
var hospitalList         = $('hospitalList');

if (downloadReferralBtn) {
  downloadReferralBtn.addEventListener('click', function() {
    if (!_sessionData.disease_class) {
      showToast('Run a diagnosis or load a demo first', 'info');
      return;
    }

    // Merge latest form values into session data before generating PDF
    var payload = Object.assign({}, _sessionData, {
      patient_name:       $('patient_name')       ? $('patient_name').value       : _sessionData.patient_name,
      patient_age:        $('patient_age')        ? $('patient_age').value        : _sessionData.patient_age,
      chief_complaint:    $('chief_complaint')    ? $('chief_complaint').value    : _sessionData.chief_complaint,
      affected_area:      $('affected_area')      ? $('affected_area').value      : _sessionData.affected_area,
      duration:           $('duration')           ? $('duration').value           : _sessionData.duration,
      progression:        $('progression')        ? $('progression').value        : _sessionData.progression,
      previous_treatment: $('previous_treatment') ? $('previous_treatment').value : _sessionData.previous_treatment,
      symptoms:           $('symptoms')           ? $('symptoms').value           : _sessionData.symptoms,
    });

    setStatus('Generating PDF', 'processing');
    downloadReferralBtn.disabled = true;
    downloadReferralBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Generating...';

    fetch('/api/referral/pdf', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    }).then(function(r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.blob();
    }).then(function(blob) {
      var url = URL.createObjectURL(blob);
      var a   = document.createElement('a');
      a.href = url;
      a.download = 'skinai-referral-' + (_sessionData.patient_name || 'patient').replace(/\s+/g,'-') + '.pdf';
      document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
      setStatus('Ready', 'success');
      showToast('Referral PDF downloaded', 'success');
    }).catch(function(e) {
      setStatus('Ready', 'idle');
      showToast('PDF failed: ' + (e.message || 'error'), 'error');
    }).finally(function() {
      downloadReferralBtn.disabled = false;
      downloadReferralBtn.innerHTML = '<i class="fas fa-download"></i> Download Referral PDF';
    });
  });
}

if (demoConsultationBtn) {
  demoConsultationBtn.addEventListener('click', function() {
    fetch('/api/consultation/demo-pdf').then(function(r) { return r.blob(); }).then(function(blob) {
      var url = URL.createObjectURL(blob);
      var a   = document.createElement('a');
      a.href = url; a.download = 'skinai-demo-consultation.pdf';
      document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
      showToast('Demo PDF downloaded', 'success');
    }).catch(function() { showToast('Download failed', 'error'); });
  });
}

function renderHospitalList(container, hospitals, district) {
  if (!container) return;
  if (!hospitals || !hospitals.length) {
    container.innerHTML = '<div class="hospital-empty">No hospitals found for "' + escapeHtml(district) + '"</div>';
    return;
  }
  var html = '';
  hospitals.forEach(function(h) {
    html += '<div class="hospital-item">';
    html += '<h4>' + escapeHtml(h.name) + '</h4>';
    html += '<p>' + escapeHtml(h.address);
    if (h.dist_km) html += ' &middot; <strong>' + h.dist_km + ' km</strong>';
    html += '</p>';
    if (h.phone) html += '<p style="margin-top:4px;color:var(--c-text-2);font-size:0.8rem;"><i class="fas fa-phone"></i> ' + escapeHtml(h.phone) + '</p>';
    html += '</div>';
  });
  container.innerHTML = html;
}

if (findHospitalsBtn) {
  findHospitalsBtn.addEventListener('click', function() {
    var district = districtInput ? districtInput.value.trim() : '';
    if (!district) { showToast('Please enter a district name', 'info'); return; }
    setStatus('Searching', 'processing');
    fetch('/api/hospitals', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ district: district })
    }).then(function(r) { return r.json(); }).then(function(data) {
      setStatus('Ready', 'success');
      renderHospitalList(hospitalList, data.hospitals, district);
    }).catch(function() { setStatus('Ready', 'idle'); showToast('Search failed', 'error'); });
  });
}

if (districtInput) {
  districtInput.addEventListener('keydown', function(e) {
    if (e.key === 'Enter') { e.preventDefault(); if (findHospitalsBtn) findHospitalsBtn.click(); }
  });
}

// ============================================================
// INSIGHTS TAB
// ============================================================
var storedBodyParts = [];

document.querySelectorAll('.insight-tab').forEach(function(tab) {
  tab.addEventListener('click', function() {
    document.querySelectorAll('.insight-tab').forEach(function(t) { t.classList.remove('active'); });
    tab.classList.add('active');
    var name = tab.getAttribute('data-insight');
    document.querySelectorAll('.insight-content').forEach(function(c) { c.style.display = 'none'; });
    var target = $('insight' + name.charAt(0).toUpperCase() + name.slice(1));
    if (target) {
      target.style.display = '';
      if (name === 'body') renderBodyMap(storedBodyParts);
      if (name === 'map')  initPrevalenceMap();
    }
  });
});

function updateInsights(demo) {
  // Overview
  var overview = $('insightOverview');
  if (overview && demo) {
    var tierLabels = ['Healthy', 'Low Urgency', 'Moderate', 'Emergency'];
    var tierColors = ['var(--c-green)', 'var(--c-green)', 'var(--c-amber)', 'var(--c-red)'];
    var t = Math.min(demo.tier || 0, 3);
    overview.innerHTML =
      '<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px;">' +
      '<div class="insight-kv"><span>Condition</span><strong>' + escapeHtml(demo.disease || '—') + '</strong></div>' +
      '<div class="insight-kv"><span>Triage Tier</span><strong style="color:' + tierColors[t] + '">Tier ' + t + ' — ' + tierLabels[t] + '</strong></div>' +
      '</div>';
  }

  // Symptoms
  var sympPanel = $('insightSymptoms');
  if (sympPanel && demo && demo.symptoms && demo.symptoms.length) {
    var syms = demo.symptoms;
    var html  = '<div class="result-label" style="margin-bottom:10px;">Symptom Frequency</div>';
    syms.forEach(function(s, i) {
      var pct = Math.max(30, 100 - i * 18);
      html += '<div style="margin-bottom:10px;">';
      html += '<div style="display:flex;justify-content:space-between;font-size:0.82rem;margin-bottom:4px;"><span>' + escapeHtml(s) + '</span><span style="color:var(--c-text-3);">' + pct + '%</span></div>';
      html += '<div style="height:6px;border-radius:3px;background:var(--glass-bg);border:1px solid var(--glass-border);">';
      html += '<div style="height:100%;width:' + pct + '%;border-radius:3px;background:linear-gradient(90deg,var(--c-blue),var(--c-purple));transition:width 0.6s ease;"></div>';
      html += '</div></div>';
    });
    sympPanel.innerHTML = html;
  }

  // Triage
  var triagePanel = $('insightTriage');
  if (triagePanel && demo) {
    var t   = Math.min(demo.tier || 0, 3);
    var pcts = [0, 0, 0, 0];
    pcts[t]  = 100;
    var labels = ['Tier 0 · Healthy', 'Tier 1 · Low', 'Tier 2 · Moderate', 'Tier 3 · Emergency'];
    var colors = ['var(--c-green)', 'var(--c-cyan)', 'var(--c-amber)', 'var(--c-red)'];
    var html = '<div class="result-label" style="margin-bottom:10px;">Triage Distribution</div>';
    labels.forEach(function(label, i) {
      html += '<div style="margin-bottom:10px;">';
      html += '<div style="display:flex;justify-content:space-between;font-size:0.82rem;margin-bottom:4px;"><span>' + label + '</span><span style="color:var(--c-text-3);">' + pcts[i] + '%</span></div>';
      html += '<div style="height:6px;border-radius:3px;background:var(--glass-bg);border:1px solid var(--glass-border);">';
      html += '<div style="height:100%;width:' + pcts[i] + '%;border-radius:3px;background:' + colors[i] + ';transition:width 0.6s ease;"></div>';
      html += '</div></div>';
    });
    triagePanel.innerHTML = html;
  }
}

// ============================================================
// BANGLADESH PREVALENCE MAP (Leaflet)
// ============================================================
var _leafletMap     = null;
var _leafletMarkers = [];
var _mapInitialized = false;

function initPrevalenceMap() {
  var container = $('bdMap');
  if (!container) return;

  // Init Leaflet map once
  if (!_mapInitialized) {
    _leafletMap = L.map('bdMap', { zoomControl: true, scrollWheelZoom: false }).setView([23.7, 90.3], 7);
    L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
      attribution: '&copy; OpenStreetMap &copy; CARTO',
      maxZoom: 12
    }).addTo(_leafletMap);
    _mapInitialized = true;
  }

  // Wire disease selector
  var sel = $('mapDiseaseSelect');
  if (sel && !sel._wired) {
    sel._wired = true;
    sel.addEventListener('change', function() { loadMapData(sel.value); });
  }

  loadMapData(sel ? sel.value : 'Tinea');
}

function loadMapData(disease) {
  fetch('/api/map/disease-burden?disease=' + encodeURIComponent(disease))
    .then(function(r) { return r.json(); })
    .then(function(data) { renderLeafletMarkers(data); })
    .catch(function(e) {
      var c = $('bdMap');
      if (c) c.innerHTML = '<div class="insight-placeholder" style="padding-top:40px;">Map data unavailable: ' + e.message + '</div>';
    });
}

function renderLeafletMarkers(data) {
  if (!_leafletMap) return;

  // Remove old markers
  _leafletMarkers.forEach(function(m) { _leafletMap.removeLayer(m); });
  _leafletMarkers = [];

  data.divisions.forEach(function(d) {
    var r = d.weight * 14;   // H→42px  M→28px  L→14px
    var circle = L.circleMarker([d.lat, d.lon], {
      radius:      r,
      color:       d.color,
      fillColor:   d.color,
      fillOpacity: 0.45,
      weight:      2,
    }).bindPopup(
      '<div style="font-family:Inter,sans-serif;min-width:140px;">' +
      '<strong style="font-size:0.95rem;">' + d.division + '</strong><br>' +
      '<span style="font-size:0.82rem;color:#888;">' + data.disease.replace(/_/g,' ') + ' · ' + data.disease_bn + '</span><br>' +
      '<span style="color:' + d.color + ';font-weight:700;font-size:0.88rem;">▪ ' + d.label + ' burden</span>' +
      '</div>'
    ).bindTooltip(d.division + ': <strong>' + d.label + '</strong> burden', { direction: 'top' });
    circle.addTo(_leafletMap);
    _leafletMarkers.push(circle);
  });

  // Update source badge
  var badge = $('mapSourceBadge');
  if (badge && data.source) badge.textContent = '📚 ' + data.source;

  // Update legend
  var legend = $('mapLegendPanel');
  if (legend) {
    var sorted = data.divisions.slice().sort(function(a,b){ return b.weight - a.weight; });
    var html = '<div class="result-label" style="margin-bottom:10px;">' + data.disease.replace(/_/g,' ') + ' · ' + data.disease_bn + '</div>';
    html += '<div class="map-legend-row"><span class="map-dot" style="background:#C0392B;"></span><span>High burden</span></div>';
    html += '<div class="map-legend-row"><span class="map-dot" style="background:#E67E22;"></span><span>Medium burden</span></div>';
    html += '<div class="map-legend-row"><span class="map-dot" style="background:#27AE60;"></span><span>Low burden</span></div>';
    html += '<hr style="border-color:var(--glass-border);margin:10px 0;">';
    sorted.forEach(function(d) {
      html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;font-size:0.8rem;">';
      html += '<span>' + d.division + '</span>';
      html += '<span style="color:' + d.color + ';font-weight:700;font-size:0.75rem;">' + d.label + '</span>';
      html += '</div>';
    });
    legend.innerHTML = html;
  }
}

// ============================================================
// BODY MAP VISUALIZATION
// ============================================================
function renderBodyMap(bodyParts) {
  var container = $('insightBody');
  if (!container) return;

  var parts = [];
  (bodyParts || []).forEach(function(p) {
    parts.push(typeof p === 'string' ? p : (p && p.name ? p.name : ''));
  });
  parts = parts.filter(Boolean);

  if (!parts.length) {
    container.innerHTML = '<div class="insight-placeholder">No body part data. Analyze a case first.</div>';
    return;
  }

  var partRegions = {
    head: {cx:100,cy:40,r:15}, face: {cx:100,cy:40,r:15}, scalp: {cx:100,cy:25,r:20},
    neck: {cx:100,cy:82,r:12}, chest: {cx:100,cy:130,r:30}, back: {cx:100,cy:130,r:30},
    abdomen: {cx:100,cy:170,r:25}, arm: {cx:25,cy:190,r:20}, arms: {cx:25,cy:190,r:20},
    hand: {cx:25,cy:230,r:12}, hands: {cx:25,cy:230,r:12},
    leg: {cx:70,cy:320,r:20}, legs: {cx:70,cy:320,r:20},
    foot: {cx:70,cy:420,r:15}, feet: {cx:70,cy:420,r:15},
    groin: {cx:100,cy:200,r:15}, elbow: {cx:25,cy:170,r:10}, knee: {cx:70,cy:320,r:10}
  };
  var palette = ['var(--c-blue)','var(--c-purple)','var(--c-green)','var(--c-amber)','var(--c-red)'];

  var svg = '<svg class="body-map-svg" viewBox="0 0 200 500" xmlns="http://www.w3.org/2000/svg">';
  svg += '<ellipse cx="100" cy="40" rx="30" ry="35" fill="none" stroke="var(--c-text-4)" stroke-width="1.5"/>';
  svg += '<rect x="88" y="75" width="24" height="15" rx="5" fill="none" stroke="var(--c-text-4)" stroke-width="1.5"/>';
  svg += '<rect x="60" y="90" width="80" height="120" rx="10" fill="none" stroke="var(--c-text-4)" stroke-width="1.5"/>';
  svg += '<path d="M60 100 L25 150 L25 230" fill="none" stroke="var(--c-text-4)" stroke-width="1.5"/>';
  svg += '<path d="M140 100 L175 150 L175 230" fill="none" stroke="var(--c-text-4)" stroke-width="1.5"/>';
  svg += '<path d="M75 210 L60 350 L60 420" fill="none" stroke="var(--c-text-4)" stroke-width="1.5"/>';
  svg += '<path d="M125 210 L140 350 L140 420" fill="none" stroke="var(--c-text-4)" stroke-width="1.5"/>';

  parts.forEach(function(part, i) {
    var key    = part.toLowerCase().trim();
    var region = partRegions[key];
    if (!region) {
      Object.keys(partRegions).forEach(function(pk) {
        if (!region && (key.indexOf(pk) !== -1 || pk.indexOf(key) !== -1)) region = partRegions[pk];
      });
    }
    if (region) {
      var color = palette[i % palette.length];
      svg += '<circle cx="' + region.cx + '" cy="' + region.cy + '" r="' + region.r + '" fill="' + color + '" opacity="0.25" stroke="' + color + '" stroke-width="2"/>';
      svg += '<text x="' + region.cx + '" y="' + (region.cy + 4) + '" text-anchor="middle" fill="' + color + '" font-size="7" font-weight="700">' + escapeHtml(part) + '</text>';
    }
  });
  svg += '</svg>';

  var legend = '<div class="body-map-legend"><h4 style="font-size:0.85rem;font-weight:700;margin-bottom:8px;">Affected Areas</h4>';
  var seen   = {};
  parts.forEach(function(part, i) {
    var key = part.toLowerCase().trim();
    if (!seen[key]) {
      seen[key] = true;
      legend += '<div class="body-map-legend-item"><div class="body-map-legend-dot" style="background:' + palette[i % palette.length] + ';"></div><span>' + escapeHtml(part) + '</span></div>';
    }
  });
  legend += '</div>';

  container.innerHTML = '<div class="body-map-container"><h4 style="margin:0 0 12px;font-size:.95rem;"><i class="fas fa-map-marked-alt"></i> Affected Body Regions</h4>' + svg + legend + '</div>';
}

// ============================================================
// DOCTIME
// ============================================================
var getDocTimeBtn   = $('getDocTimeBtn');
var doctimeResult   = $('doctimeResult');
var getMedScheduleBtn = $('getMedScheduleBtn');
var medScheduleResult = $('medScheduleResult');

if (getDocTimeBtn) {
  getDocTimeBtn.addEventListener('click', function() {
    var diagnosis = $('doctimeDiagnosis') ? $('doctimeDiagnosis').value.trim() : '';
    var triage    = $('doctimeTriage')    ? $('doctimeTriage').value    : '';
    if (!diagnosis) { showToast('Please enter a diagnosis', 'info'); return; }
    if (!triage)    { showToast('Please select a triage level', 'info'); return; }
    setStatus('Generating plan', 'processing');
    getDocTimeBtn.disabled = true;
    getDocTimeBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Generating...';
    var plans = {
      0: { when:'No rush. Routine check-up within 1-2 months if desired.', followup:'No follow-up needed unless symptoms change.', meds:'Basic moisturizer. No medication required.' },
      1: { when:'Consult a general practitioner within 1 week. Monitor daily.', followup:'Follow-up in 2 weeks if no improvement.', meds:'OTC moisturizer + mild hydrocortisone cream if recommended.' },
      2: { when:'Schedule a dermatologist within 1-2 days.', followup:'Follow-up in 1 week with your doctor.', meds:'Prescription antifungal or steroid cream as advised.' },
      3: { when:'IMMEDIATE — Go to the nearest hospital emergency room NOW.', followup:'Hospital will advise on follow-up.', meds:'Do NOT self-medicate. Seek professional care immediately.' }
    };
    var p = plans[parseInt(triage)] || plans[1];
    setTimeout(function() {
      var html = '<div class="doctime-plan">';
      html += '<div class="doctime-row"><strong style="color:var(--c-blue);"><i class="fas fa-clock"></i> When to Consult</strong><p>' + p.when + '</p></div>';
      html += '<div class="doctime-row"><strong style="color:var(--c-green);"><i class="fas fa-calendar-check"></i> Follow-Up</strong><p>' + p.followup + '</p></div>';
      html += '<div class="doctime-row"><strong style="color:var(--c-purple);"><i class="fas fa-pills"></i> Medication Note</strong><p>' + p.meds + '</p></div>';
      html += '</div>';
      if (doctimeResult) doctimeResult.innerHTML = html;
      setStatus('Ready', 'success');
      getDocTimeBtn.disabled = false;
      getDocTimeBtn.innerHTML = '<i class="fas fa-calendar-check"></i> Get Consultation Plan';
      showToast('Consultation plan generated', 'success');
    }, 500);
  });
}

if (getMedScheduleBtn) {
  getMedScheduleBtn.addEventListener('click', function() {
    var med = $('medicationInput') ? $('medicationInput').value.trim() : '';
    if (!med) { showToast('Please enter a medication name', 'info'); return; }
    var schedules = {
      topical:    { freq:'Apply twice daily (morning and night)', duration:'7-14 days', note:'Wash hands after application.' },
      cream:      { freq:'Apply twice daily (morning and night)', duration:'7-14 days', note:'Wash hands after application.' },
      ointment:   { freq:'Apply 2-3 times daily', duration:'10-14 days', note:'Apply a thin layer to affected area.' },
      tablet:     { freq:'Take once daily with food', duration:'As prescribed', note:'Complete full course.' },
      antibiotic: { freq:'Take as prescribed, usually 2-3 times daily', duration:'7-10 days', note:'Complete full course.' },
      antifungal: { freq:'Apply once daily or as directed', duration:'2-4 weeks', note:'Continue for 1 week after symptoms clear.' },
      steroid:    { freq:'Apply sparingly once or twice daily', duration:'5-7 days max', note:'Do not use on face without doctor advice.' }
    };
    var matched = null;
    var ml = med.toLowerCase();
    Object.keys(schedules).forEach(function(k) { if (!matched && ml.indexOf(k) !== -1) matched = schedules[k]; });
    if (!matched) matched = { freq:'Follow the prescription instructions provided by your doctor.', duration:'As directed', note:'Consult your pharmacist for specific timing.' };
    var html = '<div class="doctime-plan">';
    html += '<div class="doctime-row"><span class="result-label">Medication</span><strong>' + escapeHtml(med) + '</strong></div>';
    html += '<div class="doctime-row"><span class="result-label">Frequency</span><p>' + matched.freq + '</p></div>';
    html += '<div class="doctime-row"><span class="result-label">Duration</span><p>' + matched.duration + '</p></div>';
    html += '<div class="doctime-row"><span class="result-label">Note</span><p style="color:var(--c-text-3);">' + matched.note + '</p></div>';
    html += '</div>';
    if (medScheduleResult) medScheduleResult.innerHTML = html;
    showToast('Schedule generated', 'success');
  });
}

// ============================================================
// PHASE 2 NETWORK
// ============================================================
var findNetworkBtn  = $('findNetworkBtn');
var networkList     = $('networkList');
var joinNetworkBtn  = $('joinNetworkBtn');
var networkLearnBtn = $('networkLearnBtn');

if (findNetworkBtn) {
  findNetworkBtn.addEventListener('click', function() {
    var district = $('networkDistrict') ? $('networkDistrict').value.trim() : '';
    if (!district) { showToast('Please enter your district', 'info'); return; }
    setStatus('Searching network', 'processing');
    fetch('/api/hospitals', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ district: district })
    }).then(function(r) { return r.json(); }).then(function(data) {
      setStatus('Ready', 'success');
      renderHospitalList(networkList, data.hospitals, district);
    }).catch(function() { setStatus('Ready', 'idle'); showToast('Network search failed', 'error'); });
  });
}

if (joinNetworkBtn)  joinNetworkBtn.addEventListener('click',  function() { showToast('Phase 2 enrollment form coming soon!', 'info'); });
if (networkLearnBtn) networkLearnBtn.addEventListener('click', function() { showToast('Phase 2 will connect dermatologists across Bangladesh with AI tools and patient referrals.', 'info'); });

// ============================================================
// IMPACT & ETHICS
// ============================================================
var ethicsReportBtn  = $('ethicsReportBtn');
var privacyPolicyBtn = $('privacyPolicyBtn');
if (ethicsReportBtn)  ethicsReportBtn.addEventListener('click',  function() { showToast('Ethics report PDF will be available in Phase 2 release.', 'info'); });
if (privacyPolicyBtn) privacyPolicyBtn.addEventListener('click', function() { showToast('Privacy policy complies with Bangladesh DGHS and international data protection standards.', 'info'); });

// ============================================================
// PATIENT SAVE / LOAD
// ============================================================
function savePatient() {
  var data = {
    name: $('patient_name') ? $('patient_name').value : '',
    age:  $('patient_age')  ? $('patient_age').value  : '',
    chief_complaint:    $('chief_complaint')    ? $('chief_complaint').value    : '',
    affected_area:      $('affected_area')      ? $('affected_area').value      : '',
    duration:           $('duration')           ? $('duration').value           : '',
    progression:        $('progression')        ? $('progression').value        : '',
    previous_treatment: $('previous_treatment') ? $('previous_treatment').value : '',
    symptoms:           $('symptoms')           ? $('symptoms').value           : '',
    savedAt: new Date().toISOString()
  };
  if (!data.name.trim() && !data.symptoms.trim() && !data.chief_complaint.trim()) {
    showToast('Fill at least one field before saving', 'warning');
    return;
  }
  var patients = JSON.parse(localStorage.getItem('skinai_patients') || '[]');
  var existing = -1;
  patients.forEach(function(p, i) { if (p.name === data.name && p.age === data.age) existing = i; });
  if (existing > -1) { patients[existing] = data; showToast('Patient updated: ' + (data.name || 'Unnamed'), 'success'); }
  else               { patients.push(data);         showToast('Patient saved: '   + (data.name || 'Unnamed'), 'success'); }
  localStorage.setItem('skinai_patients', JSON.stringify(patients));
}

function loadPatient(index) {
  var patients = JSON.parse(localStorage.getItem('skinai_patients') || '[]');
  if (!patients[index]) return;
  var p = patients[index];
  if ($('patient_name'))       $('patient_name').value       = p.name || '';
  if ($('patient_age'))        $('patient_age').value        = p.age  || '';
  if ($('chief_complaint'))    $('chief_complaint').value    = p.chief_complaint    || '';
  if ($('affected_area'))      $('affected_area').value      = p.affected_area      || '';
  if ($('duration'))           $('duration').value           = p.duration           || '';
  if ($('progression'))        $('progression').value        = p.progression        || '';
  if ($('previous_treatment')) $('previous_treatment').value = p.previous_treatment || '';
  if ($('symptoms'))           $('symptoms').value           = p.symptoms           || '';
  showToast('Patient loaded: ' + (p.name || 'Unnamed'), 'success');
}

function showPatientList() {
  var patients = JSON.parse(localStorage.getItem('skinai_patients') || '[]');
  if (!patients.length) { showToast('No saved patients found', 'info'); return; }
  var list = '<div style="position:fixed;top:0;left:0;right:0;bottom:0;z-index:9999;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,0.6);" onclick="this.remove()">';
  list += '<div class="card glass" style="max-width:500px;width:90%;max-height:80vh;overflow-y:auto;" onclick="event.stopPropagation()">';
  list += '<div class="card-header"><div style="display:flex;align-items:center;gap:10px;"><i class="fas fa-notes-medical"></i><h3 style="margin:0;">Saved Patients</h3></div>';
  list += '<button class="btn-icon glass ms-auto" onclick="this.closest(\'div[style*=\\\"position:fixed\\\"]\').remove()"><i class="fas fa-times"></i></button></div>';
  list += '<div class="card-body" style="max-height:60vh;overflow-y:auto;">';
  patients.forEach(function(p, i) {
    var dt = p.savedAt ? new Date(p.savedAt).toLocaleDateString() : '';
    list += '<div class="patient-card-item" onclick="loadPatient(' + i + ');document.querySelector(\'[style*=\\\"position:fixed\\\"]\').remove()">';
    list += '<div style="display:flex;justify-content:space-between;align-items:center;">';
    list += '<div><strong>' + escapeHtml(p.name || 'Unnamed') + '</strong>';
    list += '<div style="font-size:.8rem;color:var(--c-text-3);">' + (p.age ? 'Age: ' + p.age + ' | ' : '') + escapeHtml(p.chief_complaint || '') + '</div></div>';
    list += '<span style="font-size:.7rem;color:var(--c-text-4);">' + dt + '</span>';
    list += '</div></div>';
  });
  list += '</div></div></div>';
  var div = document.createElement('div');
  div.innerHTML = list;
  document.body.appendChild(div);
}

document.addEventListener('DOMContentLoaded', function() {
  var saveBtn = $('savePatientBtn');
  if (saveBtn) saveBtn.addEventListener('click', savePatient);
  var viewBtn = $('viewPatientsBtn');
  if (viewBtn) viewBtn.addEventListener('click', showPatientList);
});

// ============================================================
// ETHICS SUB-TABS
// ============================================================
document.querySelectorAll('[data-ethics]').forEach(function(tab) {
  tab.addEventListener('click', function() {
    document.querySelectorAll('[data-ethics]').forEach(function(t) { t.classList.remove('active'); });
    tab.classList.add('active');
    var name = tab.getAttribute('data-ethics');
    document.querySelectorAll('.ethics-panel').forEach(function(p) { p.style.display = 'none'; });
    var map = { business:'ethicsBusiness', ethics:'ethicsEthics', arch:'ethicsArch', scale:'ethicsScale', nrb:'ethicsNrb' };
    var target = $(map[name]);
    if (target) { target.style.display = ''; if (name === 'nrb') renderNrbList(); }
  });
});

// ============================================================
// NRB SPONSOR WIDGET
// ============================================================
var _nrbPledges = [
  { name:'Tania Ahmed',     country:'USA',          district:'Rangpur',     amount:100 },
  { name:'Mohammad Karim',  country:'UK',           district:'Rajshahi',    amount: 50 },
  { name:'Nasrin Begum',    country:'Saudi Arabia', district:'Bogura',      amount: 25 },
  { name:'Rashid Khan',     country:'UAE',          district:'Dinajpur',    amount:200 },
  { name:'Ahmed Hossain',   country:'Malaysia',     district:'Pabna',       amount: 25 },
  { name:'Farhana Islam',   country:'Canada',       district:'Naogaon',     amount: 50 },
  { name:'Imran Chowdhury', country:'Australia',    district:'Kurigram',    amount:100 },
  { name:'Sumaiya Rahman',  country:'Japan',        district:'Joypurhat',   amount: 25 },
  { name:'Bilal Mahmud',    country:'Italy',        district:'Sirajganj',   amount: 50 },
  { name:'Anisa Khatun',    country:'Singapore',    district:'Lalmonirhat', amount: 25 },
];

function _nrbRefreshStats() {
  var total      = _nrbPledges.reduce(function(s,p) { return s + p.amount; }, 0);
  var screenings = total * 5;
  var countries  = new Set(_nrbPledges.map(function(p) { return p.country; })).size;
  var districts  = new Set(_nrbPledges.map(function(p) { return p.district; })).size;
  if ($('nrbTotal'))      $('nrbTotal').textContent      = '$' + total.toLocaleString();
  if ($('nrbScreenings')) $('nrbScreenings').textContent = screenings.toLocaleString();
  if ($('nrbCountries'))  $('nrbCountries').textContent  = countries;
  if ($('nrbDistricts'))  $('nrbDistricts').textContent  = districts;
}

function renderNrbList() {
  _nrbRefreshStats();
  var list = $('nrbPledgeList');
  if (!list) return;
  var html = '';
  _nrbPledges.slice().reverse().forEach(function(p) {
    html += '<div class="nrb-pledge-item">';
    html += '<div><strong>' + escapeHtml(p.name) + '</strong> <span style="color:var(--c-text-3);font-size:0.75rem;">· ' + escapeHtml(p.country) + '</span></div>';
    html += '<div style="font-size:0.8rem;color:var(--c-text-2);">Sponsoring <strong>' + escapeHtml(p.district) + '</strong> — ' + (p.amount * 5).toLocaleString() + ' free screenings</div>';
    html += '<div style="font-size:0.75rem;color:var(--c-green);font-weight:700;">$' + p.amount + ' pledged</div>';
    html += '</div>';
  });
  list.innerHTML = html;
}

function nrbPledge() {
  var name     = $('nrbName')     ? $('nrbName').value.trim()     : '';
  var country  = $('nrbCountry')  ? $('nrbCountry').value         : '';
  var district = $('nrbDistrict') ? $('nrbDistrict').value        : '';
  var amount   = $('nrbAmount')   ? parseInt($('nrbAmount').value) : 100;
  if (!name)     { showToast('Please enter your name', 'info'); return; }
  if (!country)  { showToast('Please select a country', 'info'); return; }
  if (!district) { showToast('Please select a district', 'info'); return; }
  _nrbPledges.push({ name: name, country: country, district: district, amount: amount });
  if ($('nrbName')) $('nrbName').value = '';
  renderNrbList();
  showToast('Thank you! ' + (amount * 5).toLocaleString() + ' free screenings pledged for ' + district, 'success');
}

// Init NRB list on first load
if ($('nrbPledgeList')) renderNrbList();

// ============================================================
// INIT
// ============================================================
setStatus('Ready', 'idle');
if (heroScreen) heroScreen.style.display = '';
if (mainArea)   mainArea.style.display   = 'none';

console.log('SkinAI Bangladesh — App initialized');
