// Асинхронна взаємодія з REST API соцмережі (Fetch API) без перезавантаження сторінки
(() => {
  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content;

  async function api(url, method) {
    const response = await fetch(url, {
      method,
      headers: { "X-CSRFToken": csrfToken, Accept: "application/json" },
      credentials: "same-origin",
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error?.message || `Помилка ${response.status}`);
    }
    return data;
  }

  function showError(message) {
    const toast = document.createElement("div");
    toast.className = "alert alert-danger position-fixed bottom-0 end-0 m-3 shadow";
    toast.style.zIndex = 2000;
    toast.textContent = message;
    document.body.append(toast);
    setTimeout(() => toast.remove(), 3500);
  }

  // Лайки та обране
  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    event.preventDefault();

    if (button.dataset.login) {
      window.location = button.dataset.login; // гостя відправляємо на вхід
      return;
    }

    const active = button.classList.contains("active");
    button.disabled = true;
    try {
      const data = await api(button.dataset.url, active ? "DELETE" : "POST");
      const isActive = button.dataset.action === "like" ? data.liked : data.bookmarked;
      button.classList.toggle("active", isActive);
      button.setAttribute("aria-pressed", String(isActive));
      const icon = button.querySelector(".bi");
      const name = button.dataset.action === "like" ? "heart" : "bookmark";
      icon.className = `bi bi-${name}${isActive ? "-fill" : ""}`;
      if (button.dataset.action === "like") {
        button.querySelector(".count").textContent = data.likes;
        if (isActive) button.classList.add("pop");
        setTimeout(() => button.classList.remove("pop"), 300);
      }
    } catch (error) {
      showError(error.message);
    } finally {
      button.disabled = false;
    }
  });

  // Підписка / відписка
  document.addEventListener("submit", async (event) => {
    const form = event.target.closest("form.js-follow");
    if (!form) return;
    event.preventDefault();

    const following = form.dataset.following === "true";
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      const data = await api(form.dataset.api, following ? "DELETE" : "POST");
      // Оновлюємо всі кнопки цього користувача на сторінці
      document.querySelectorAll(`form.js-follow[data-username="${form.dataset.username}"]`).forEach((other) => {
        other.dataset.following = String(data.following);
        const otherButton = other.querySelector("button");
        otherButton.textContent = data.following ? "Відписатися" : "Підписатися";
        otherButton.classList.toggle("btn-primary", !data.following);
        otherButton.classList.toggle("btn-outline-secondary", data.following);
      });
      document.querySelectorAll(`[data-followers-of="${form.dataset.username}"]`).forEach((counter) => {
        counter.textContent = data.followers;
      });
    } catch (error) {
      showError(error.message);
    } finally {
      button.disabled = false;
    }
  });

  // Дзвіночок: кожні 30 с оновлюємо кількість непрочитаних сповіщень
  const bell = document.querySelector("[data-unread-url]");
  if (bell) {
    const badge = bell.querySelector(".notification-badge");
    const refresh = async () => {
      try {
        const response = await fetch(bell.dataset.unreadUrl, { headers: { Accept: "application/json" } });
        if (!response.ok) return;
        const { unread } = await response.json();
        badge.textContent = unread;
        badge.classList.toggle("d-none", unread === 0);
      } catch {
        // мережа недоступна — спробуємо наступного разу
      }
    };
    setInterval(refresh, 30000);
  }
})();
