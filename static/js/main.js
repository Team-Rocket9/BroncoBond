// CPP Connect Main JavaScript
document.addEventListener('DOMContentLoaded', function() {
  // Tooltips
  var tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
  tooltipTriggerList.map(function (el) { return new bootstrap.Tooltip(el); });

  // Popovers
  var popoverTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="popover"]'));
  popoverTriggerList.map(function (el) { return new bootstrap.Popover(el); });

  // Auto-hide alerts
  document.querySelectorAll('.alert:not(.alert-permanent)').forEach(function(alert) {
    setTimeout(function() {
      new bootstrap.Alert(alert).close();
    }, 5000);
  });

  // Bootstrap form validation
  document.querySelectorAll('.needs-validation').forEach(function(form) {
    form.addEventListener('submit', function(event) {
      if (!form.checkValidity()) {
        event.preventDefault();
        event.stopPropagation();
      }
      form.classList.add('was-validated');
    });
  });

  // Password validation
  const passwordInput = document.getElementById('password');
  if (passwordInput) {
    passwordInput.addEventListener('input', function() {
      validatePassword(this.value);
    });
  }

  // Password visibility toggle
  const togglePasswordBtn = document.getElementById('togglePassword');
  if (togglePasswordBtn) {
    togglePasswordBtn.addEventListener('click', function() {
      const passwordField = document.getElementById('password');
      const icon = document.getElementById('togglePasswordIcon');
      
      if (passwordField.type === 'password') {
        passwordField.type = 'text';
        icon.classList.remove('fa-eye');
        icon.classList.add('fa-eye-slash');
      } else {
        passwordField.type = 'password';
        icon.classList.remove('fa-eye-slash');
        icon.classList.add('fa-eye');
      }
    });
  }

  // Email domain hint
  const emailInput = document.getElementById('email');
  if (emailInput) {
    emailInput.addEventListener('blur', function() {
      if (this.value && !this.value.endsWith('@cpp.edu')) {
        showFieldError(this, 'Please use your CPP email address');
      } else {
        clearFieldError(this);
      }
    });
  }

  // Character counter
  document.querySelectorAll('textarea[maxlength]').forEach(function(textarea) {
    const maxLength = textarea.getAttribute('maxlength');
    const counter = document.createElement('small');
    counter.className = 'text-muted character-counter';
    counter.textContent = `0/${maxLength} characters`;
    textarea.parentNode.appendChild(counter);
    textarea.addEventListener('input', function() {
      const current = this.value.length;
      counter.textContent = `${current}/${maxLength} characters`;
      counter.classList.toggle('text-warning', current > maxLength * 0.9);
    });
  });

  // Smooth scroll
  document.querySelectorAll('a[href^="#"]').forEach(function(anchor) {
    anchor.addEventListener('click', function(e) {
      const target = document.querySelector(this.getAttribute('href'));
      if (target) {
        e.preventDefault();
        target.scrollIntoView({behavior:'smooth', block:'start'});
      }
    });
  });

  // Loading state (skip WebSocket chat form)
  document.querySelectorAll('form').forEach(function(form) {
    if (form.id === 'message-form') return; // <-- do not disable chat form submit
    form.addEventListener('submit', function () {
      const btn = form.querySelector('button[type="submit"]');
      if (!btn) return;
      setTimeout(function () {
        btn.classList.add('loading');
        btn.disabled = true;
        btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Processing...';
      }, 0);
    });
  });

  updateProfileCompletionProgress();
});

// (helpers unchanged below)
function validatePassword(pw) {
  const requirements = {
    uppercase: /[A-Z]/.test(pw),
    special: /[^A-Za-z0-9]/.test(pw),
    letters: /[a-z]/.test(pw),  // Changed from 'lowercase' to 'letters' to match HTML ID
    numbers: /[0-9]/.test(pw)
  };

  // Update requirement indicators
  Object.keys(requirements).forEach(req => {
    const element = document.getElementById(`req-${req}`);
    if (element) {
      if (requirements[req]) {
        element.classList.remove('text-danger');
        element.classList.add('text-success');
        // Add checkmark icon
        if (!element.querySelector('.fa-check')) {
          element.innerHTML = element.innerHTML.replace(/^/, '<i class="fas fa-check me-1"></i>');
        }
      } else {
        element.classList.remove('text-success');
        element.classList.add('text-danger');
        // Remove checkmark icon
        element.innerHTML = element.innerHTML.replace(/<i class="fas fa-check me-1"><\/i>\s*/, '');
      }
    }
  });

  return requirements;
}

function showFieldError(field, msg) {
  clearFieldError(field);
  const err = document.createElement('div');
  err.className = 'invalid-feedback d-block';
  err.textContent = msg;
  field.classList.add('is-invalid');
  field.parentNode.appendChild(err);
}
function clearFieldError(field) {
  field.classList.remove('is-invalid');
  const err = field.parentNode.querySelector('.invalid-feedback');
  if (err) err.remove();
}
function updateProfileCompletionProgress() {
  const form = document.querySelector('form[action*="profile"]');
  if (!form) return;
  const req = form.querySelectorAll('[required]');
  const filled = Array.from(req).filter(f => f.value.trim() !== '');
  const pct = Math.round((filled.length / (req.length || 1)) * 100);
  console.log(`Profile completion: ${pct}%`);
}

// Chat helpers (optional progressive enhancement)
function initializeChat() {
  const messageForm = document.getElementById('message-form');
  const messageInput = document.getElementById('message-input');
  const chatMessages = document.getElementById('chat-messages');
  if (!messageForm || !messageInput || !chatMessages) return;

  // Auto-resize textarea
  messageInput.addEventListener('input', function() {
    this.style.height = 'auto';
    this.style.height = Math.min(this.scrollHeight, 120) + 'px';
  });

  // Send on Enter (Shift+Enter for newline)
  messageInput.addEventListener('keydown', function(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (this.value.trim()) {
        messageForm.dispatchEvent(new Event('submit'));
      }
    }
  });

  // Auto-scroll when nodes change
  const observer = new MutationObserver(function() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
  });
  observer.observe(chatMessages, { childList: true, subtree: true });

  messageInput.focus();
}
if (window.location.pathname.includes('/chat/')) {
  initializeChat();
}