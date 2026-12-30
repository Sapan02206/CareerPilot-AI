/* ==========================================================================
   CareerPilot AI — Career Readiness Dashboard Controller
   Drives /dashboard, /api/projects, /api/progress with dual-theme Chart.js
   ========================================================================== */

let radarChartInstance = null;
let progressChartInstance = null;
let lastDashboardData = null;
let lastProgressData = null;

function esc(value) {
  if (window.CareerPilotTheme && typeof window.CareerPilotTheme.escapeHtml === 'function') {
    return window.CareerPilotTheme.escapeHtml(value);
  }
  return String(value == null ? '' : value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function getThemeTokens() {
  const cs = getComputedStyle(document.documentElement);
  const val = (name, fallback) => (cs.getPropertyValue(name) || '').trim() || fallback;
  return {
    text: val('--cp-text', '#0f172a'),
    textSecondary: val('--cp-text-secondary', '#475569'),
    textMuted: val('--cp-text-muted', '#64748b'),
    accent: val('--cp-accent', '#4f46e5'),
    accentSoft: val('--cp-accent-soft', 'rgba(79,70,229,0.12)'),
    success: val('--cp-success', '#059669'),
    warning: val('--cp-warning', '#d97706'),
    danger: val('--cp-danger', '#dc2626'),
    info: val('--cp-info', '#0284c7'),
    gridLine: val('--cp-grid-line', 'rgba(15,23,42,0.08)'),
    ringTrack: val('--cp-ring-track', '#e2e8f0'),
    surface: val('--cp-surface', '#ffffff'),
  };
}

function getScoreTone(score) {
  if (score >= 75) return 'success';
  if (score >= 45) return 'warning';
  return 'danger';
}

function getScoreColor(score, tokens) {
  if (score >= 75) return tokens.success;
  if (score >= 45) return tokens.warning;
  return tokens.danger;
}

document.addEventListener('DOMContentLoaded', () => {
  loadDashboard();

  const refreshBtn = document.getElementById('refreshBtn');
  if (refreshBtn) {
    refreshBtn.addEventListener('click', () => {
      showOverlay(true);
      loadDashboard().finally(() => showOverlay(false));
    });
  }

  const saveProjBtn = document.getElementById('saveProjectBtn');
  if (saveProjBtn) {
    saveProjBtn.addEventListener('click', saveProject);
  }

  const projectModalEl = document.getElementById('addProjectModal');
  if (projectModalEl) {
    projectModalEl.addEventListener('hidden.bs.modal', () => {
      const detIdEl = document.getElementById('projDetectedId');
      if (detIdEl) detIdEl.value = '';
      const labelEl = document.getElementById('addProjectModalLabel');
      if (labelEl) {
        labelEl.innerHTML = '<i class="bi bi-folder-plus me-2" style="color: var(--cp-accent);"></i>Add Portfolio Project';
      }
      const btnEl = document.getElementById('saveProjectBtn');
      if (btnEl) btnEl.textContent = 'Save Project';
    });
  }

  // Re-render canvas/charts when theme switches without re-fetching APIs
  window.addEventListener('careerpilot:themechange', () => {
    if (lastDashboardData && lastDashboardData.readiness) {
      drawScoreRing(lastDashboardData.readiness.overall_score || 0);
      renderRadarChart(lastDashboardData.readiness);
    }
    if (lastProgressData) {
      renderProgressChart(lastProgressData);
    }
  });
});

window.reloadDashboard = function () {
  showOverlay(true);
  return loadDashboard().finally(() => showOverlay(false));
};

function showOverlay(visible) {
  const el = document.getElementById('loadingOverlay');
  if (el) el.classList.toggle('active', Boolean(visible));
}

function showSkeleton(visible) {
  const el = document.getElementById('dashboardSkeleton');
  if (el) el.style.display = visible ? 'block' : 'none';
}

function showError(msg) {
  showSkeleton(false);
  document.getElementById('dashboardContent').style.display = 'none';
  document.getElementById('errorState').style.display = 'block';
  const msgEl = document.getElementById('errorMsg');
  if (msgEl && msg) msgEl.textContent = msg;
}

function showToast(msg, tone) {
  if (window.CareerPilotTheme && typeof window.CareerPilotTheme.toast === 'function') {
    window.CareerPilotTheme.toast(msg, tone);
  }
}

async function loadDashboard() {
  try {
    const res = await fetch('/dashboard');
    const data = await res.json();

    if (!res.ok) {
      if (data.error === 'No resume uploaded yet' || data.action === 'upload_resume') {
        showError('No active resume analysis was found for this session. Upload your resume to unlock readiness scoring, ATS diagnostics, and progress tracking.');
        return;
      }
      showError(data.error || 'Failed to load dashboard data.');
      return;
    }

    lastDashboardData = data;
    renderDashboard(data);
    await Promise.all([loadProjects(), loadProgress()]);
  } catch (err) {
    console.error('Dashboard load error:', err);
    showError('Could not connect to the CareerPilot AI server. Please refresh or try again.');
  }
}

function renderDashboard(data) {
  showSkeleton(false);
  document.getElementById('errorState').style.display = 'none';
  document.getElementById('dashboardContent').style.display = 'block';

  const r = data.readiness || {};
  const gaps = data.gap_analysis || {};
  const summary = gaps.summary || {};
  const targetRole = data.target_role || 'Target Role';

  // Role badge & modal label
  const roleBadge = document.getElementById('roleBadge');
  if (roleBadge) roleBadge.textContent = 'Target Role: ' + targetRole;

  const kpiTargetRole = document.getElementById('kpiTargetRole');
  if (kpiTargetRole) kpiTargetRole.textContent = targetRole;

  const prefCurrentRoleText = document.getElementById('cpPrefCurrentRoleText');
  if (prefCurrentRoleText) prefCurrentRoleText.textContent = targetRole;

  // Overall score + Tier label
  const overall = Math.round(r.overall_score || 0);
  const overallEl = document.getElementById('overallScore');
  const kpiOverallCard = document.getElementById('kpiOverallCard');
  if (overallEl) overallEl.textContent = overall + '%';
  if (kpiOverallCard) kpiOverallCard.textContent = overall + '%';
  drawScoreRing(overall);

  const tierEl = document.getElementById('kpiReadinessTier');
  if (tierEl) {
    if (overall >= 75) {
      tierEl.textContent = 'Strong Alignment';
      tierEl.className = 'cp-pill cp-pill-success';
    } else if (overall >= 45) {
      tierEl.textContent = 'Developing Fit';
      tierEl.className = 'cp-pill cp-pill-warning';
    } else {
      tierEl.textContent = 'Foundational Stage';
      tierEl.className = 'cp-pill cp-pill-danger';
    }
  }

  // Sub-KPI cards
  const skillScore = Math.round(r.skill_match_score || 0);
  const expScore = Math.round(r.experience_score || 0);
  const evScore = Math.round(r.evidence_score || 0);

  document.getElementById('kpiSkillMatch').textContent = skillScore + '%';
  document.getElementById('kpiExperience').textContent = expScore + '%';
  document.getElementById('kpiEvidence').textContent = evScore + '%';

  const reqMatched = summary.matched_required_count ?? (gaps.matched_required || []).length;
  const reqTotal = summary.total_required ?? (reqMatched + (gaps.missing_required || []).length);
  const kpiSkillMeta = document.getElementById('kpiSkillMeta');
  if (kpiSkillMeta) {
    kpiSkillMeta.textContent = `${reqMatched} of ${reqTotal} required skills matched`;
  }

  // ATS summary in overview + full ATS card
  const ats = data.ats_score;
  const kpiAtsScore = document.getElementById('kpiAtsScore');
  const kpiAtsGrade = document.getElementById('kpiAtsGrade');
  const kpiAtsCard = document.getElementById('kpiAtsCard');
  const kpiAtsMeta = document.getElementById('kpiAtsMeta');

  if (ats && typeof ats.total_score === 'number') {
    const atsVal = Math.round(ats.total_score);
    const atsTone = atsVal >= 75 ? 'cp-pill-success' : atsVal >= 55 ? 'cp-pill-warning' : 'cp-pill-danger';
    if (kpiAtsScore) kpiAtsScore.textContent = atsVal + '%';
    if (kpiAtsGrade) {
      kpiAtsGrade.textContent = `Grade ${ats.grade || '—'} · ${ats.grade_label || ''}`.trim();
      kpiAtsGrade.className = 'cp-pill ' + atsTone;
    }
    if (kpiAtsCard) kpiAtsCard.textContent = atsVal + '%';
    if (kpiAtsMeta) kpiAtsMeta.textContent = `Grade ${ats.grade || '—'} · ${ats.word_count || 0} words`;
    renderATSCard(ats);
    document.getElementById('atsEmptyFallback').style.display = 'none';
  } else {
    if (kpiAtsScore) kpiAtsScore.textContent = 'N/A';
    if (kpiAtsGrade) {
      kpiAtsGrade.textContent = 'Not Run';
      kpiAtsGrade.className = 'cp-pill';
    }
    if (kpiAtsCard) kpiAtsCard.textContent = 'N/A';
    if (kpiAtsMeta) kpiAtsMeta.textContent = 'Upload via workspace for ATS audit';
    document.getElementById('atsCard').style.display = 'none';
    document.getElementById('atsEmptyFallback').style.display = 'block';
  }

  renderRadarChart(r);
  renderBreakdown(r);
  renderSkillsAnalysis(gaps);
  renderRecommendations(data.recommendations || []);
  renderDetectedProjects(data.detected_projects || []);
}

function drawScoreRing(score) {
  const canvas = document.getElementById('scoreRingCanvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const tokens = getThemeTokens();
  const dpr = window.devicePixelRatio || 1;
  const size = 96;

  canvas.width = size * dpr;
  canvas.height = size * dpr;
  canvas.style.width = size + 'px';
  canvas.style.height = size + 'px';
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

  const cx = size / 2;
  const cy = size / 2;
  const radius = 40;
  const lineWidth = 8;

  ctx.clearRect(0, 0, size, size);

  // Track
  ctx.beginPath();
  ctx.arc(cx, cy, radius, 0, 2 * Math.PI);
  ctx.strokeStyle = tokens.ringTrack;
  ctx.lineWidth = lineWidth;
  ctx.stroke();

  // Value arc
  const clamped = Math.max(0, Math.min(100, Number(score) || 0));
  if (clamped > 0) {
    const start = -Math.PI / 2;
    const end = start + (clamped / 100) * 2 * Math.PI;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, start, end);
    ctx.strokeStyle = getScoreColor(clamped, tokens);
    ctx.lineWidth = lineWidth;
    ctx.lineCap = 'round';
    ctx.stroke();
  }
}

function renderRadarChart(r) {
  const canvas = document.getElementById('radarChart');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const tokens = getThemeTokens();

  if (radarChartInstance) radarChartInstance.destroy();

  radarChartInstance = new Chart(ctx, {
    type: 'radar',
    data: {
      labels: ['Skill Match (50%)', 'Experience (30%)', 'Evidence (20%)'],
      datasets: [
        {
          label: 'Candidate Readiness',
          data: [
            Math.round(r.skill_match_score || 0),
            Math.round(r.experience_score || 0),
            Math.round(r.evidence_score || 0),
          ],
          backgroundColor: tokens.accentSoft,
          borderColor: tokens.accent,
          borderWidth: 2,
          pointBackgroundColor: tokens.accent,
          pointBorderColor: tokens.surface,
          pointBorderWidth: 2,
          pointRadius: 4,
          pointHoverRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        r: {
          min: 0,
          max: 100,
          ticks: {
            stepSize: 25,
            color: tokens.textMuted,
            backdropColor: 'transparent',
            font: { size: 10, family: 'Inter, sans-serif' },
          },
          grid: { color: tokens.gridLine },
          angleLines: { color: tokens.gridLine },
          pointLabels: {
            color: tokens.text,
            font: { size: 11, weight: '600', family: 'Inter, sans-serif' },
          },
        },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (ctxItem) => ` ${ctxItem.parsed.r}%`,
          },
        },
      },
    },
  });
}

function renderBreakdown(r) {
  const bd = r.breakdown || {};
  const items = [
    {
      label: 'Skill Match',
      weight: '50% weight',
      score: Math.round(r.skill_match_score || 0),
      contrib: bd.skill_match ? bd.skill_match.contribution : ((r.skill_match_score || 0) * 0.5).toFixed(1),
      tone: 'accent',
    },
    {
      label: 'Experience Depth',
      weight: '30% weight',
      score: Math.round(r.experience_score || 0),
      contrib: bd.experience ? bd.experience.contribution : ((r.experience_score || 0) * 0.3).toFixed(1),
      tone: 'info',
    },
    {
      label: 'Portfolio Evidence',
      weight: '20% weight',
      score: Math.round(r.evidence_score || 0),
      contrib: bd.evidence ? bd.evidence.contribution : ((r.evidence_score || 0) * 0.2).toFixed(1),
      tone: 'success',
    },
  ];

  const container = document.getElementById('breakdownDetails');
  if (!container) return;

  container.innerHTML = items
    .map((item) => {
      const fillClass = item.tone === 'accent' ? '' : `is-${item.tone}`;
      return `
        <div>
          <div class="d-flex justify-content-between align-items-baseline mb-1">
            <div>
              <span class="small fw-semibold">${esc(item.label)}</span>
              <span class="small text-muted ms-1">(${esc(item.weight)})</span>
            </div>
            <div class="small tabular-nums">
              <span class="fw-semibold">${item.score}%</span>
              <span class="text-muted ms-1">&middot; +${esc(item.contrib)} pts</span>
            </div>
          </div>
          <div class="cp-progress-track">
            <div class="cp-progress-fill ${fillClass}" style="width: ${Math.max(0, Math.min(100, item.score))}%"></div>
          </div>
        </div>
      `;
    })
    .join('');
}

function renderSkillsAnalysis(gaps) {
  const matchedReq = gaps.matched_required || [];
  const matchedOpt = gaps.matched_optional || [];
  const missingReq = gaps.missing_required || [];
  const missingOpt = gaps.missing_optional || [];
  const summary = gaps.summary || {};

  // Top summary pills
  const pillsWrap = document.getElementById('skillsSummaryPills');
  if (pillsWrap) {
    pillsWrap.innerHTML = `
      <span class="cp-pill cp-pill-success"><i class="bi bi-check-circle"></i> ${matchedReq.length}/${summary.total_required ?? matchedReq.length + missingReq.length} Required Matched</span>
      <span class="cp-pill cp-pill-info"><i class="bi bi-plus-circle"></i> ${matchedOpt.length}/${summary.total_optional ?? matchedOpt.length + missingOpt.length} Optional Matched</span>
      <span class="cp-pill ${missingReq.length > 0 ? 'cp-pill-danger' : 'cp-pill-success'}">${missingReq.length} High Priority Gaps</span>
    `;
  }

  document.getElementById('matchedSummaryCount').textContent = `${matchedReq.length + matchedOpt.length} matched`;
  document.getElementById('gapsSummaryCount').textContent = `${missingReq.length + missingOpt.length} missing`;

  // Strengths Panel
  const matchedContainer = document.getElementById('matchedSkills');
  let matchedHtml = '';

  if (matchedReq.length === 0 && matchedOpt.length === 0) {
    matchedHtml = `
      <div class="cp-empty">
        <div class="cp-empty-icon"><i class="bi bi-search"></i></div>
        <div class="small fw-semibold mb-1">No Matching Role Skills Detected Yet</div>
        <div class="small text-muted">Upload a resume with explicit skills or switch your target role in settings.</div>
      </div>
    `;
  } else {
    if (matchedReq.length > 0) {
      matchedHtml += `
        <div class="mb-3">
          <div class="small fw-semibold mb-2">Required Skills Covered (${matchedReq.length})</div>
          <div class="cp-skill-grid">
            ${matchedReq
              .map((s) => {
                const yrs = Number(s.experience_years || 0);
                const yrTag = yrs > 0 ? `<span class="cp-skill-sub">${yrs}y</span>` : '';
                return `<span class="cp-skill-chip is-matched"><i class="bi bi-check-circle-fill"></i><span>${esc(s.skill)}</span>${yrTag}</span>`;
              })
              .join('')}
          </div>
        </div>
      `;
    }
    if (matchedOpt.length > 0) {
      matchedHtml += `
        <div>
          <div class="small fw-semibold mb-2">Optional &amp; Bonus Skills (${matchedOpt.length})</div>
          <div class="cp-skill-grid">
            ${matchedOpt
              .map((s) => {
                const yrs = Number(s.experience_years || 0);
                const yrTag = yrs > 0 ? `<span class="cp-skill-sub">${yrs}y</span>` : '';
                return `<span class="cp-skill-chip"><i class="bi bi-check2" style="color: var(--cp-info);"></i><span>${esc(s.skill)}</span>${yrTag}</span>`;
              })
              .join('')}
          </div>
        </div>
      `;
    }
  }
  matchedContainer.innerHTML = matchedHtml;

  // Skill Gaps Panel (Grouped by Priority)
  const gapsContainer = document.getElementById('skillGaps');
  let gapsHtml = '';

  if (missingReq.length === 0 && missingOpt.length === 0) {
    gapsHtml = `
      <div class="cp-alert cp-alert-success">
        <i class="bi bi-check-circle-fill" style="color: var(--cp-success);"></i>
        <div>
          <div class="fw-semibold">Full Role Skill Coverage</div>
          <div class="small text-muted">No missing required or optional skills were detected for this role.</div>
        </div>
      </div>
    `;
  } else {
    if (missingReq.length > 0) {
      gapsHtml += `
        <div class="mb-3">
          <div class="d-flex align-items-center justify-content-between mb-2">
            <span class="small fw-semibold">Required Skills Missing (${missingReq.length})</span>
            <span class="cp-pill cp-pill-danger">High Priority</span>
          </div>
          <div class="cp-skill-grid">
            ${missingReq
              .map(
                (s) =>
                  `<span class="cp-skill-chip is-missing-high" title="${esc(s.reason || 'Required for target role')}"><i class="bi bi-exclamation-circle-fill"></i><span>${esc(s.skill)}</span></span>`
              )
              .join('')}
          </div>
        </div>
      `;
    }

    if (missingOpt.length > 0) {
      gapsHtml += `
        <div>
          <div class="d-flex align-items-center justify-content-between mb-2">
            <span class="small fw-semibold">Optional Skills to Consider (${missingOpt.length})</span>
            <span class="cp-pill cp-pill-warning">Medium Priority</span>
          </div>
          <div class="cp-skill-grid">
            ${missingOpt
              .map(
                (s) =>
                  `<span class="cp-skill-chip is-missing-med" title="${esc(s.reason || 'Recommended for role')}"><i class="bi bi-dash-circle"></i><span>${esc(s.skill)}</span></span>`
              )
              .join('')}
          </div>
        </div>
      `;
    }
  }
  gapsContainer.innerHTML = gapsHtml;
}

function renderRecommendations(recs) {
  const container = document.getElementById('recommendations');
  if (!container) return;

  if (!recs || recs.length === 0) {
    container.innerHTML = `
      <div class="cp-empty">
        <div class="cp-empty-icon"><i class="bi bi-check2-all"></i></div>
        <div class="small fw-semibold mb-1">No Immediate Action Items</div>
        <div class="small text-muted">Your current skill and evidence metrics show strong alignment with this role.</div>
      </div>
    `;
    return;
  }

  container.innerHTML = recs
    .map((rec) => {
      const pr = String(rec.priority || 'medium').toLowerCase();
      const prClass = pr === 'high' ? 'priority-high' : pr === 'low' ? 'priority-low' : 'priority-medium';
      const badgeTone = pr === 'high' ? 'cp-pill-danger' : pr === 'low' ? 'cp-pill-success' : 'cp-pill-warning';
      const prLabel = pr.charAt(0).toUpperCase() + pr.slice(1) + ' Priority';

      return `
        <div class="cp-rec-item ${prClass}">
          <div class="d-flex align-items-start justify-content-between gap-2 mb-1 flex-wrap">
            <div class="fw-semibold small">${esc(rec.title)}</div>
            <span class="cp-pill ${badgeTone}">${esc(prLabel)}</span>
          </div>
          <p class="small text-muted mb-2">${esc(rec.detail)}</p>
          <div class="d-flex align-items-center justify-content-between flex-wrap gap-2 small">
            ${rec.action ? `<span style="color: var(--cp-accent);" class="fw-medium"><i class="bi bi-arrow-return-right me-1"></i>${esc(rec.action)}</span>` : '<span></span>'}
            ${rec.estimated_time ? `<span class="text-muted tabular-nums"><i class="bi bi-clock me-1"></i>${esc(rec.estimated_time)}</span>` : ''}
          </div>
        </div>
      `;
    })
    .join('');
}

function renderATSCard(ats) {
  const card = document.getElementById('atsCard');
  const badge = document.getElementById('atsScoreBadge');
  const content = document.getElementById('atsContent');
  if (!card || !ats) return;

  card.style.display = 'block';
  const total = Math.round(ats.total_score || 0);
  const badgeClass = total >= 75 ? 'cp-pill-success' : total >= 55 ? 'cp-pill-warning' : 'cp-pill-danger';
  badge.className = 'cp-pill ' + badgeClass;
  badge.textContent = `${total}% · Grade ${ats.grade || '—'}`;

  const bd = ats.breakdown || {};
  const cats = [
    { name: 'Keyword Match', data: bd.keyword_match },
    { name: 'Section Structure', data: bd.section_structure },
    { name: 'Contact Info', data: bd.contact_info },
    { name: 'Quantification', data: bd.quantification },
    { name: 'Action Verbs', data: bd.action_verbs },
    { name: 'Formatting', data: bd.formatting },
  ];

  const factorsHtml = cats
    .filter((c) => c.data && typeof c.data === 'object')
    .map((c) => {
      const rawScore = Number(c.data.score);
      const pct = Number.isFinite(rawScore) ? Math.max(0, Math.min(100, Math.round(rawScore))) : 0;
      const weightTag = c.data.weight ? ` · ${esc(c.data.weight)} wt` : '';
      const fillTone = pct >= 70 ? 'is-success' : pct >= 45 ? 'is-warning' : 'is-danger';
      return `
        <div class="mb-2">
          <div class="d-flex justify-content-between small mb-1">
            <span class="fw-medium">${esc(c.name)}</span>
            <span class="text-muted tabular-nums">${pct}%${weightTag}</span>
          </div>
          <div class="cp-progress-track">
            <div class="cp-progress-fill ${fillTone}" style="width: ${pct}%"></div>
          </div>
        </div>
      `;
    })
    .join('');

  const tips = (ats.improvement_tips || []).slice(0, 3);
  const tipsHtml =
    tips.length > 0
      ? `
        <div class="mt-3 pt-3" style="border-top: 1px solid var(--cp-border-subtle);">
          <div class="small fw-semibold mb-2">Top ATS Improvements</div>
          <div class="d-flex flex-column gap-2">
            ${tips
              .map(
                (t) => `
                <div class="cp-list-row py-2 px-3 small">
                  <div class="d-flex justify-content-between gap-2 mb-1">
                    <span class="fw-semibold">${esc(t.category || 'Improvement')}</span>
                    <span class="cp-pill ${t.priority === 'High' ? 'cp-pill-danger' : 'cp-pill-warning'}">${esc(t.impact || t.priority || '')}</span>
                  </div>
                  <div class="text-muted">${esc(t.tip)}</div>
                </div>
              `
              )
              .join('')}
          </div>
        </div>
      `
      : '';

  content.innerHTML = `
    <div class="d-flex align-items-center justify-content-between flex-wrap gap-2 mb-3 p-2 rounded-3" style="background: var(--cp-surface-subtle);">
      <div class="small">
        <span class="fw-semibold">${esc(ats.grade_label || 'ATS Assessment')}</span>
        <span class="text-muted ms-2">${ats.word_count || 0} words parsed</span>
      </div>
      <span class="small fw-bold tabular-nums">${total}/100</span>
    </div>
    ${factorsHtml}
    ${tipsHtml}
  `;
}

function renderDetectedProjects(detectedProjects) {
  const banner = document.getElementById('detectedProjectsBanner');
  const bannerText = document.getElementById('detectedProjectsBannerText');
  const section = document.getElementById('detectedProjectsSection');
  const badge = document.getElementById('detectedProjectsCountBadge');
  const container = document.getElementById('detectedProjectsList');
  if (!section || !container) return;

  const visibleItems = (detectedProjects || []).filter((p) => p && p.status !== 'dismissed');
  const pendingItems = visibleItems.filter((p) => p.status === 'pending');

  if (visibleItems.length === 0) {
    if (banner) banner.style.display = 'none';
    section.style.display = 'none';
    container.innerHTML = '';
    return;
  }

  section.style.display = 'block';
  if (badge) {
    if (pendingItems.length > 0) {
      badge.className = 'cp-pill cp-pill-info';
      badge.textContent = `${pendingItems.length} pending review`;
    } else {
      badge.className = 'cp-pill cp-pill-success';
      badge.textContent = `${visibleItems.length} confirmed`;
    }
  }

  if (banner) {
    if (pendingItems.length > 0) {
      banner.style.display = 'flex';
      if (bannerText) {
        const noun = pendingItems.length === 1 ? 'project' : 'projects';
        bannerText.textContent = `${pendingItems.length} ${noun} detected from your uploaded resume. Confirm below to include in Portfolio Evidence (unconfirmed projects are excluded).`;
      }
    } else {
      banner.style.display = 'none';
    }
  }

  container.innerHTML = `
    <div class="row g-3">
      ${visibleItems
        .map((p) => {
          const isAdded = p.status === 'added';
          const cat = p.category || 'Personal';
          const catClass =
            cat === 'Professional' ? 'cp-pill-accent' : cat === 'Academic' ? 'cp-pill-info' : '';
          const skills = (p.skills_used || [])
            .map((s) => `<span class="cp-skill-chip">${esc(s)}</span>`)
            .join('');
          const safeGithub =
            p.github_url && /^https?:\/\//i.test(p.github_url) ? esc(p.github_url) : '';
          const safeLive =
            p.live_url && /^https?:\/\//i.test(p.live_url) ? esc(p.live_url) : '';

          return `
            <div class="col-md-6" data-detected-id="${esc(p.id)}">
              <div class="cp-list-row h-100 d-flex flex-column justify-content-between gap-2">
                <div>
                  <div class="d-flex justify-content-between align-items-start gap-2 mb-1 flex-wrap">
                    <div class="fw-semibold">${esc(p.title)}</div>
                    <div class="d-flex align-items-center gap-1 flex-wrap">
                      <span class="cp-pill ${catClass}">${esc(cat)} Project</span>
                      ${isAdded ? '<span class="cp-pill cp-pill-success"><i class="bi bi-check-circle-fill"></i> Added</span>' : ''}
                    </div>
                  </div>
                  ${p.description ? `<p class="small text-muted mb-2">${esc(p.description)}</p>` : '<p class="small text-muted fst-italic mb-2">No description detected &mdash; use Edit Details to add context.</p>'}
                  ${skills ? `<div class="cp-skill-grid mb-2">${skills}</div>` : '<div class="small text-muted mb-2">No recognized technologies tagged.</div>'}
                  ${
                    safeGithub || safeLive
                      ? `<div class="d-flex flex-wrap gap-3 small mb-2">
                          ${safeGithub ? `<a href="${safeGithub}" target="_blank" rel="noopener noreferrer" class="fw-medium"><i class="bi bi-github me-1"></i>GitHub Repository</a>` : ''}
                          ${safeLive ? `<a href="${safeLive}" target="_blank" rel="noopener noreferrer" class="fw-medium"><i class="bi bi-box-arrow-up-right me-1"></i>Live Demo</a>` : ''}
                        </div>`
                      : ''
                  }
                </div>
                <div class="d-flex align-items-center justify-content-end gap-2 flex-wrap pt-2" style="border-top: 1px solid var(--cp-border-subtle);">
                  ${
                    isAdded
                      ? `<span class="small text-muted"><i class="bi bi-check2-circle me-1" style="color: var(--cp-success);"></i>Included in Portfolio Projects</span>`
                      : `
                        <button type="button" class="cp-btn cp-btn-danger-ghost cp-btn-sm" onclick="dismissDetectedProject('${esc(p.id)}')">
                          <i class="bi bi-x-lg"></i> Dismiss
                        </button>
                        <button type="button" class="cp-btn cp-btn-secondary cp-btn-sm" onclick="openEditDetectedProject('${esc(p.id)}')">
                          <i class="bi bi-pencil"></i> Edit Details
                        </button>
                        <button type="button" class="cp-btn cp-btn-primary cp-btn-sm" onclick="confirmDetectedProject('${esc(p.id)}')">
                          <i class="bi bi-plus-circle"></i> Add to Portfolio
                        </button>
                      `
                  }
                </div>
              </div>
            </div>
          `;
        })
        .join('')}
    </div>
  `;
}

function getDetectedProjectById(detectedId) {
  const list = (lastDashboardData && lastDashboardData.detected_projects) || [];
  return list.find((p) => p && p.id === detectedId) || null;
}

function openEditDetectedProject(detectedId) {
  const item = getDetectedProjectById(detectedId);
  if (!item) return;

  const detIdEl = document.getElementById('projDetectedId');
  const titleEl = document.getElementById('projTitle');
  const descEl = document.getElementById('projDesc');
  const skillsEl = document.getElementById('projSkills');
  const startEl = document.getElementById('projStart');
  const endEl = document.getElementById('projEnd');
  const urlEl = document.getElementById('projUrl');
  const labelEl = document.getElementById('addProjectModalLabel');
  const btnEl = document.getElementById('saveProjectBtn');

  if (detIdEl) detIdEl.value = detectedId;
  if (titleEl) titleEl.value = item.title || '';
  if (descEl) descEl.value = item.description || '';
  if (skillsEl) skillsEl.value = (item.skills_used || []).join(', ');
  if (startEl) startEl.value = '';
  if (endEl) endEl.value = '';
  if (urlEl) urlEl.value = item.project_url || item.live_url || item.github_url || '';
  if (labelEl) {
    labelEl.innerHTML = '<i class="bi bi-pencil-square me-2" style="color: var(--cp-accent);"></i>Review &amp; Edit Detected Project';
  }
  if (btnEl) btnEl.textContent = 'Confirm & Add to Portfolio';

  const modalEl = document.getElementById('addProjectModal');
  const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
  modal.show();
}

async function confirmDetectedProject(detectedId) {
  const item = getDetectedProjectById(detectedId);
  if (!item) return;
  try {
    const res = await fetch('/api/detected-projects/confirm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ detected_id: detectedId }),
    });
    const payload = await res.json();
    if (!res.ok) {
      showToast(payload.error || 'Could not add detected project.', 'danger');
      return;
    }
    showToast(
      payload.duplicate
        ? 'Project is already in your portfolio.'
        : 'Project confirmed and Evidence score updated.',
      payload.duplicate ? 'info' : 'success'
    );
    await loadDashboard();
  } catch (_) {
    showToast('Network error while confirming project.', 'danger');
  }
}

async function dismissDetectedProject(detectedId) {
  try {
    const res = await fetch('/api/detected-projects/dismiss', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ detected_id: detectedId }),
    });
    const payload = await res.json();
    if (!res.ok) {
      showToast(payload.error || 'Could not dismiss project.', 'danger');
      return;
    }
    if (lastDashboardData && Array.isArray(lastDashboardData.detected_projects)) {
      lastDashboardData.detected_projects = lastDashboardData.detected_projects.map((p) =>
        p && p.id === detectedId ? { ...p, status: 'dismissed' } : p
      );
      renderDetectedProjects(lastDashboardData.detected_projects);
    }
    showToast('Detected project dismissed.', 'info');
  } catch (_) {
    showToast('Network error while dismissing project.', 'danger');
  }
}

async function loadProjects() {
  try {
    const res = await fetch('/api/projects');
    const data = await res.json();
    renderProjects(data.projects || []);
  } catch (err) {
    console.error('Error loading projects:', err);
  }
}

function renderProjects(projects) {
  const container = document.getElementById('projectsList');
  if (!container) return;

  if (!projects || projects.length === 0) {
    container.innerHTML = `
      <div class="cp-empty">
        <div class="cp-empty-icon"><i class="bi bi-folder-plus"></i></div>
        <div class="fw-semibold small mb-1">No Portfolio Projects Added Yet</div>
        <div class="small text-muted mb-3">Add personal, academic, or open-source projects to document applied skills for your Evidence score.</div>
        <button type="button" class="cp-btn cp-btn-secondary cp-btn-sm" data-bs-toggle="modal" data-bs-target="#addProjectModal">
          <i class="bi bi-plus-lg"></i> Add Your First Project
        </button>
      </div>
    `;
    return;
  }

  container.innerHTML = `
    <div class="row g-3">
      ${projects
        .map((p) => {
          const skills = (p.skills_used || [])
            .map((s) => `<span class="cp-skill-chip">${esc(s)}</span>`)
            .join('');
          const safeUrl =
            p.project_url && /^https?:\/\//i.test(p.project_url) ? esc(p.project_url) : '';
          return `
            <div class="col-md-6">
              <div class="cp-list-row h-100 d-flex flex-column justify-content-between gap-2">
                <div>
                  <div class="d-flex justify-content-between align-items-start gap-2 mb-1">
                    <div class="fw-semibold">${esc(p.title)}</div>
                    <button type="button" class="cp-btn cp-btn-danger-ghost cp-btn-sm" onclick="deleteProject(${Number(p.id)})" aria-label="Delete project">
                      <i class="bi bi-trash"></i>
                    </button>
                  </div>
                  ${p.description ? `<p class="small text-muted mb-2">${esc(p.description)}</p>` : ''}
                  ${skills ? `<div class="cp-skill-grid mb-2">${skills}</div>` : ''}
                </div>
                <div class="d-flex align-items-center justify-content-between small text-muted pt-2" style="border-top: 1px solid var(--cp-border-subtle);">
                  <span>${p.start_date ? `<i class="bi bi-calendar3 me-1"></i>${esc(p.start_date)}${p.end_date ? ' &ndash; ' + esc(p.end_date) : ' &ndash; Present'}` : 'Undated project'}</span>
                  ${safeUrl ? `<a href="${safeUrl}" target="_blank" rel="noopener noreferrer" class="fw-medium">Repository <i class="bi bi-box-arrow-up-right ms-1"></i></a>` : ''}
                </div>
              </div>
            </div>
          `;
        })
        .join('')}
    </div>
  `;
}

async function saveProject() {
  const detectedId = ((document.getElementById('projDetectedId') || {}).value || '').trim();
  const titleEl = document.getElementById('projTitle');
  const title = (titleEl.value || '').trim();
  if (!title) {
    titleEl.focus();
    showToast('Project title is required.', 'warning');
    return;
  }

  const desc = (document.getElementById('projDesc').value || '').trim();
  const skillsStr = (document.getElementById('projSkills').value || '').trim();
  const startDate = document.getElementById('projStart').value || null;
  const endDate = document.getElementById('projEnd').value || null;
  const url = (document.getElementById('projUrl').value || '').trim() || null;

  const skillsList = skillsStr
    ? skillsStr
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean)
    : [];

  const saveBtn = document.getElementById('saveProjectBtn');
  saveBtn.disabled = true;

  try {
    const endpoint = detectedId ? '/api/detected-projects/confirm' : '/api/projects';
    const bodyPayload = {
      title,
      description: desc,
      skills_used: skillsList,
      start_date: startDate,
      end_date: endDate,
      project_url: url,
    };
    if (detectedId) bodyPayload.detected_id = detectedId;

    const res = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(bodyPayload),
    });

    if (res.ok) {
      const payload = await res.json();
      const modalEl = document.getElementById('addProjectModal');
      const modal = bootstrap.Modal.getInstance(modalEl);
      if (modal) modal.hide();
      document.getElementById('projectForm').reset();
      const detIdEl = document.getElementById('projDetectedId');
      if (detIdEl) detIdEl.value = '';
      showToast(
        payload.duplicate
          ? 'Project is already in your portfolio.'
          : 'Project added and Evidence score updated.',
        payload.duplicate ? 'info' : 'success'
      );
      await loadDashboard();
    } else {
      const err = await res.json();
      showToast(err.error || 'Could not save project.', 'danger');
    }
  } catch (err) {
    showToast('Network error while saving project.', 'danger');
  } finally {
    saveBtn.disabled = false;
  }
}

async function deleteProject(id) {
  if (!confirm('Remove this project from your session portfolio?')) return;
  try {
    const res = await fetch(`/api/projects/${id}`, { method: 'DELETE' });
    if (res.ok) {
      showToast('Project removed.', 'info');
      await loadDashboard();
    } else {
      showToast('Could not remove project.', 'danger');
    }
  } catch (_) {
    showToast('Network error while removing project.', 'danger');
  }
}

async function loadProgress() {
  try {
    const res = await fetch('/api/progress');
    const data = await res.json();
    lastProgressData = data;
    renderProgressChart(data);
  } catch (err) {
    console.error('Error loading progress:', err);
  }
}

function renderProgressChart(data) {
  const timeline = (data && data.timeline) || [];
  const chartBox = document.getElementById('progressChartContainer');
  const emptyState = document.getElementById('progressEmptyState');
  const timelineEl = document.getElementById('progressTimeline');
  const deltaBadge = document.getElementById('progressDeltaBadge');

  if (timeline.length === 0) {
    if (chartBox) chartBox.style.display = 'none';
    if (deltaBadge) deltaBadge.style.display = 'none';
    if (emptyState) {
      emptyState.style.display = 'block';
      emptyState.innerHTML = `
        <div class="cp-empty">
          <div class="cp-empty-icon"><i class="bi bi-clock-history"></i></div>
          <div class="small fw-semibold mb-1">No Historical Snapshots for ${esc((data && data.target_role) || 'This Role')}</div>
          <div class="small text-muted">Upload revised resumes for the same target role to track readiness improvement over time.</div>
        </div>
      `;
    }
    if (timelineEl) timelineEl.innerHTML = '';
    return;
  }

  if (chartBox) chartBox.style.display = 'block';
  if (emptyState) emptyState.style.display = 'none';

  const rawDelta =
    typeof data.improvement === 'number'
      ? data.improvement
      : data.improvement &&
          typeof data.improvement === 'object' &&
          typeof data.improvement.overall_delta === 'number'
        ? data.improvement.overall_delta
        : NaN;
  if (deltaBadge && timeline.length > 1 && Number.isFinite(rawDelta)) {
    deltaBadge.style.display = 'inline-flex';
    if (rawDelta > 0) {
      deltaBadge.className = 'cp-pill cp-pill-success';
      deltaBadge.textContent = `+${rawDelta.toFixed(1)}% change`;
    } else if (rawDelta < 0) {
      deltaBadge.className = 'cp-pill cp-pill-danger';
      deltaBadge.textContent = `${rawDelta.toFixed(1)}% change`;
    } else {
      deltaBadge.className = 'cp-pill';
      deltaBadge.textContent = '0.0% change';
    }
  } else if (deltaBadge) {
    deltaBadge.style.display = 'none';
  }

  const canvas = document.getElementById('progressChart');
  const ctx = canvas.getContext('2d');
  const tokens = getThemeTokens();
  if (progressChartInstance) progressChartInstance.destroy();

  const labels = timeline.map((t) =>
    new Date(t.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
  );

  progressChartInstance = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [
        {
          label: 'Overall Readiness',
          data: timeline.map((t) => t.overall_score),
          borderColor: tokens.accent,
          backgroundColor: tokens.accentSoft,
          fill: true,
          tension: 0.3,
          borderWidth: 2,
          pointRadius: 4,
          pointHoverRadius: 6,
        },
        {
          label: 'Skill Match',
          data: timeline.map((t) => t.skill_match_score),
          borderColor: tokens.success,
          borderDash: [4, 4],
          borderWidth: 1.75,
          tension: 0.3,
          pointRadius: 3,
          fill: false,
        },
        {
          label: 'Experience',
          data: timeline.map((t) => t.experience_score),
          borderColor: tokens.info,
          borderDash: [4, 4],
          borderWidth: 1.75,
          tension: 0.3,
          pointRadius: 3,
          fill: false,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        y: {
          min: 0,
          max: 100,
          ticks: {
            color: tokens.textMuted,
            callback: (v) => v + '%',
            font: { size: 11, family: 'Inter, sans-serif' },
          },
          grid: { color: tokens.gridLine },
        },
        x: {
          ticks: {
            color: tokens.textMuted,
            font: { size: 11, family: 'Inter, sans-serif' },
          },
          grid: { display: false },
        },
      },
      plugins: {
        legend: {
          position: 'bottom',
          labels: {
            color: tokens.textSecondary,
            usePointStyle: true,
            boxWidth: 8,
            padding: 14,
            font: { size: 11, family: 'Inter, sans-serif' },
          },
        },
      },
    },
  });

  if (timelineEl) {
    timelineEl.innerHTML = `
      <div class="d-flex flex-column gap-2">
        ${timeline
          .slice(-4)
          .reverse()
          .map(
            (t) => `
            <div class="cp-list-row py-2 px-3 d-flex align-items-center justify-content-between gap-2 small">
              <div>
                <div class="fw-medium">${esc(t.target_role || data.target_role || 'Target Role')}</div>
                <div class="text-muted">${new Date(t.date).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' })}</div>
              </div>
              <div class="text-end tabular-nums">
                <span class="fw-bold">${Math.round(t.overall_score || 0)}%</span>
                <div class="text-muted" style="font-size: 0.74rem;">Skills ${Math.round(t.skill_match_score || 0)}% &middot; Exp ${Math.round(t.experience_score || 0)}%</div>
              </div>
            </div>
          `
          )
          .join('')}
      </div>
    `;
  }
}
