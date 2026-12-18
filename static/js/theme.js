/* ==========================================================================
   CareerPilot AI — Theme Persistence & Session Preferences Controller
   Loaded synchronously in <head> to prevent theme flash (FOUC).
   ========================================================================== */
(function () {
  const STORAGE_KEY = 'careerpilot_theme';

  function getPreferredTheme() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === 'light' || saved === 'dark') {
        return saved;
      }
    } catch (_) {
      // Ignore storage restrictions
    }
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      return 'dark';
    }
    return 'light';
  }

  function applyTheme(theme, persist) {
    const resolved = theme === 'dark' ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', resolved);
    if (persist) {
      try {
        localStorage.setItem(STORAGE_KEY, resolved);
      } catch (_) {
        // Ignore storage restrictions
      }
    }
    updateThemeButtons(resolved);
    window.dispatchEvent(new CustomEvent('careerpilot:themechange', { detail: { theme: resolved } }));
    return resolved;
  }

  function updateThemeButtons(resolved) {
    const buttons = document.querySelectorAll('[data-theme-toggle]');
    buttons.forEach((btn) => {
      const icon = btn.querySelector('i');
      const label = btn.querySelector('[data-theme-label]');
      if (resolved === 'dark') {
        btn.setAttribute('aria-label', 'Switch to light mode');
        btn.setAttribute('title', 'Switch to light mode');
        if (icon) icon.className = 'bi bi-sun';
        if (label) label.textContent = 'Light';
      } else {
        btn.setAttribute('aria-label', 'Switch to dark mode');
        btn.setAttribute('title', 'Switch to dark mode');
        if (icon) icon.className = 'bi bi-moon-stars';
        if (label) label.textContent = 'Dark';
      }
    });

    const radios = document.querySelectorAll('input[name="cpThemeOption"]');
    radios.forEach((radio) => {
      radio.checked = radio.value === resolved;
    });
  }

  // Apply immediately before first paint
  const initialTheme = getPreferredTheme();
  document.documentElement.setAttribute('data-theme', initialTheme);

  window.CareerPilotTheme = {
    get: function () {
      return document.documentElement.getAttribute('data-theme') || 'light';
    },
    set: function (theme) {
      return applyTheme(theme, true);
    },
    toggle: function () {
      const next = this.get() === 'dark' ? 'light' : 'dark';
      return applyTheme(next, true);
    },
    escapeHtml: function (value) {
      if (value === null || value === undefined) return '';
      return String(value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    },
    toast: function (message, tone) {
      const wrap = document.getElementById('cpToastWrap');
      if (!wrap) return;
      const el = document.createElement('div');
      el.className = 'cp-toast';
      const iconMap = {
        success: 'bi-check-circle-fill text-success',
        danger: 'bi-exclamation-triangle-fill text-danger',
        warning: 'bi-exclamation-circle-fill text-warning',
        info: 'bi-info-circle-fill text-primary'
      };
      const iconClass = iconMap[tone] || iconMap.info;
      el.innerHTML = `<i class="bi ${iconClass}"></i><span>${this.escapeHtml(message)}</span>`;
      wrap.appendChild(el);
      setTimeout(() => {
        el.style.opacity = '0';
        el.style.transition = 'opacity 0.2s ease';
        setTimeout(() => el.remove(), 220);
      }, 3200);
    }
  };

  document.addEventListener('DOMContentLoaded', function () {
    updateThemeButtons(window.CareerPilotTheme.get());

    document.querySelectorAll('[data-theme-toggle]').forEach((btn) => {
      btn.addEventListener('click', function () {
        window.CareerPilotTheme.toggle();
      });
    });

    document.querySelectorAll('input[name="cpThemeOption"]').forEach((radio) => {
      radio.addEventListener('change', function () {
        if (this.checked) {
          window.CareerPilotTheme.set(this.value);
        }
      });
    });

    const mobileToggle = document.getElementById('cpMobileNavToggle');
    const mobileDrawer = document.getElementById('cpMobileDrawer');
    if (mobileToggle && mobileDrawer) {
      mobileToggle.addEventListener('click', function () {
        const isOpen = mobileDrawer.classList.toggle('open');
        mobileToggle.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
      });
    }

    // Wire Preferences Modal role list if opened
    const prefsModal = document.getElementById('cpPreferencesModal');
    if (prefsModal) {
      prefsModal.addEventListener('show.bs.modal', async function () {
        const roleSelect = document.getElementById('cpPrefTargetRole');
        if (!roleSelect || roleSelect.dataset.loaded === '1') return;
        try {
          const res = await fetch('/api/roles?grouped=true');
          if (!res.ok) {
            roleSelect.innerHTML = '<option value="">Keep current role</option>';
            return;
          }
          const payload = await res.json();
          const currentLabel = document.getElementById('cpPrefCurrentRoleText');
          const activeRole = currentLabel ? currentLabel.textContent.trim() : '';

          const rawGrouped =
            payload && typeof payload === 'object'
              ? payload.grouped && typeof payload.grouped === 'object' && !Array.isArray(payload.grouped)
                ? payload.grouped
                : payload
              : {};

          const categoryEntries = Object.entries(rawGrouped).filter(
            ([, roles]) => Array.isArray(roles) && roles.length > 0
          );

          roleSelect.innerHTML = '<option value="">Keep current role</option>';
          categoryEntries.forEach(([cat, roles]) => {
            const og = document.createElement('optgroup');
            og.label = cat;
            roles.forEach((role) => {
              if (typeof role !== 'string' || !role.trim()) return;
              const opt = document.createElement('option');
              opt.value = role;
              opt.textContent = role;
              if (activeRole && role === activeRole) opt.selected = true;
              og.appendChild(opt);
            });
            if (og.children.length > 0) {
              roleSelect.appendChild(og);
            }
          });
          if (categoryEntries.length > 0) {
            roleSelect.dataset.loaded = '1';
          }
        } catch (_) {
          roleSelect.innerHTML = '<option value="">Keep current role</option>';
        }
      });

      const savePrefsBtn = document.getElementById('cpSavePreferencesBtn');
      if (savePrefsBtn) {
        savePrefsBtn.addEventListener('click', async function () {
          const roleVal = (document.getElementById('cpPrefTargetRole') || {}).value || '';
          const emailVal = ((document.getElementById('cpPrefEmail') || {}).value || '').trim();
          if (!roleVal && !emailVal) {
            const modalInst = bootstrap.Modal.getInstance(prefsModal);
            if (modalInst) modalInst.hide();
            return;
          }
          if (!roleVal) {
            window.CareerPilotTheme.toast('Select a target role to update your session preference.', 'warning');
            return;
          }
          savePrefsBtn.disabled = true;
          try {
            const res = await fetch('/set-target-role', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ target_role: roleVal, email: emailVal || undefined })
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || 'Failed to update preferences');
            const modalInst = bootstrap.Modal.getInstance(prefsModal);
            if (modalInst) modalInst.hide();
            window.CareerPilotTheme.toast('Target role updated: ' + data.target_role, 'success');
            if (typeof window.reloadDashboard === 'function') {
              window.reloadDashboard();
            }
          } catch (err) {
            window.CareerPilotTheme.toast(err.message || 'Could not save preferences', 'danger');
          } finally {
            savePrefsBtn.disabled = false;
          }
        });
      }
    }
  });
})();
