const chart = document.querySelector("#expense-distribution");

if (chart) {
    const links = [...chart.querySelectorAll("[data-chart-code]")];
    const note = chart.querySelector("[data-chart-note]");
    const selected = chart.querySelector(".chart-link[aria-current]");

    function showCurrency(active) {
        if (!note) return;
        const link = active || selected;
        chart.toggleAttribute("data-chart-highlighted", Boolean(link));
        note.textContent = link ? link.dataset.chartLabel : "By number of expenses";
        for (const item of links) {
            item.toggleAttribute("data-chart-highlight", Boolean(link && item.dataset.chartCode === link.dataset.chartCode));
        }
    }

    for (const link of links) {
        link.addEventListener("pointerenter", () => showCurrency(link));
        link.addEventListener("pointerleave", () => {
            const focused = document.activeElement;
            showCurrency(links.includes(focused) ? focused : null);
        });
        link.addEventListener("focus", () => showCurrency(link));
        link.addEventListener("blur", () => showCurrency(null));
    }
    showCurrency(null);
}
