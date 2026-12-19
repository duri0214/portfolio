(() => {
    const panel = document.querySelector("[data-ja-department-l-panel]");
    if (!panel) return;

    const table = panel.querySelector("[data-ja-department-l-table]");
    const heading = panel.querySelector("[data-ja-selected-metric]");
    const buttons = panel.querySelectorAll("[data-ja-metric-button]");
    const values = table.querySelectorAll("[data-ja-metric-value]");

    buttons.forEach((button) => {
        button.addEventListener("click", () => {
            const selectedMetric = button.dataset.jaMetric;

            buttons.forEach((candidate) => {
                const isSelected = candidate === button;
                candidate.setAttribute("aria-pressed", String(isSelected));
                candidate.classList.toggle("active", isSelected);
            });
            values.forEach((value) => {
                value.hidden = value.dataset.jaMetricValue !== selectedMetric;
            });
            heading.textContent = button.dataset.jaMetricLabel;
        });
    });
})();
