// Mobile menu toggle
const menuToggle = document.getElementById("menuToggle");
const navLinks = document.getElementById("navLinks");
if (menuToggle && navLinks) {
  menuToggle.addEventListener("click", () => navLinks.classList.toggle("open"));
}

// Confirm before destructive actions (delete event / cancel booking).
// Any form with data-confirm="..." asks first.
document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});

// Live search/filter on the home page: hide cards as the user types.
// The server-side search (form submit) also works without JavaScript.
const searchInput = document.getElementById("searchInput");
const categorySelect = document.getElementById("categorySelect");
const cards = document.querySelectorAll(".event-card[data-title]");

function liveFilter() {
  const text = (searchInput?.value || "").toLowerCase();
  const category = categorySelect?.value || "";
  cards.forEach((card) => {
    const matchesText = card.dataset.title.includes(text);
    const matchesCategory = !category || card.dataset.category === category;
    card.style.display = matchesText && matchesCategory ? "" : "none";
  });
}
if (searchInput) searchInput.addEventListener("input", liveFilter);
if (categorySelect) categorySelect.addEventListener("change", liveFilter);
