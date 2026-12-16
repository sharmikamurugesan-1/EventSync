// EventSync Core UI Helpers: Lucide init, mobile drawer, sidebar drawer, confirmation modal, toasts

document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) {
    window.lucide.createIcons();
  }

  // Public mobile navbar drawer
  const mobileMenuBtn = document.getElementById("mobileMenuBtn");
  const mobileDrawer = document.getElementById("mobileDrawer");
  if (mobileMenuBtn && mobileDrawer) {
    mobileMenuBtn.addEventListener("click", () => {
      mobileDrawer.classList.toggle("open");
    });
  }

  // Dashboard mobile sidebar drawer
  const sidebarToggle = document.getElementById("sidebarToggle");
  const appSidebar = document.getElementById("appSidebar");
  const sidebarOverlay = document.getElementById("sidebarOverlay");
  if (sidebarToggle && appSidebar && sidebarOverlay) {
    const closeSidebar = () => {
      appSidebar.classList.remove("open");
      sidebarOverlay.classList.remove("open");
    };
    sidebarToggle.addEventListener("click", () => {
      appSidebar.classList.toggle("open");
      sidebarOverlay.classList.toggle("open");
    });
    sidebarOverlay.addEventListener("click", closeSidebar);
  }

  // Auto-dismiss flash toasts after 5 seconds
  document.querySelectorAll(".toast[data-auto-dismiss='true']").forEach((el) => {
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 0.25s ease";
      setTimeout(() => el.remove(), 260);
    }, 5000);
  });

  // Prevent double-submission on forms
  document.querySelectorAll("form[data-prevent-double='true']").forEach((form) => {
    form.addEventListener("submit", () => {
      const btn = form.querySelector("button[type='submit']");
      if (btn && !btn.disabled) {
        btn.disabled = true;
        const originalText = btn.innerHTML;
        btn.dataset.originalHtml = originalText;
        btn.innerHTML = "Processing...";
      }
    });
  });
});

// Global toast helper
window.showToast = function (message, category = "info") {
  let container = document.getElementById("toastContainer");
  if (!container) {
    container = document.createElement("div");
    container.id = "toastContainer";
    container.className = "toast-container";
    document.body.appendChild(container);
  }
  const toast = document.createElement("div");
  toast.className = `toast ${category}`;
  toast.innerHTML = `<div style="flex:1;font-size:0.86rem;">${escapeHtml(message)}</div>
    <button type="button" class="btn btn-ghost btn-sm" style="padding:0.15rem 0.4rem;" onclick="this.parentElement.remove()">✕</button>`;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 5000);
};

window.escapeHtml = function (str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
};

// Reusable Confirmation Modal for destructive actions
window.confirmAction = function (formElement, title, message) {
  const backdrop = document.getElementById("confirmModal");
  if (!backdrop) return true;
  document.getElementById("confirmModalTitle").textContent = title || "Confirm Action";
  document.getElementById("confirmModalMessage").textContent = message || "Are you sure you want to proceed?";
  const confirmBtn = document.getElementById("confirmModalSubmit");
  confirmBtn.onclick = () => {
    backdrop.classList.remove("open");
    formElement.submit();
  };
  backdrop.classList.add("open");
  return false;
};

window.closeConfirmModal = function () {
  const backdrop = document.getElementById("confirmModal");
  if (backdrop) backdrop.classList.remove("open");
};

window.markNotificationRead = async function (id, btnEl) {
  const csrf = document.querySelector("meta[name='csrf-token']")?.content || "";
  const res = await fetch(`/api/notifications/${id}/read`, {
    method: "POST",
    headers: { "X-CSRFToken": csrf },
  });
  if (res.ok && btnEl) {
    const card = btnEl.closest("[data-notif-card]");
    if (card) card.style.opacity = "0.65";
    btnEl.remove();
    window.showToast("Notification marked as read.", "success");
  }
};
