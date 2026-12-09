const dialog = document.querySelector("#currency-dialog");

if (dialog) {
    const trigger = document.querySelector("#add-currency");
    const search = document.querySelector("#currency-search");
    const empty = document.querySelector("#currency-search-empty");
    const choices = [...dialog.querySelectorAll("[data-currency]")];

    function normalize(text) {
        return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    }

    function filterCurrencies() {
        const query = normalize(search.value.trim());
        let matches = 0;
        for (const choice of choices) {
            choice.hidden = !normalize(choice.dataset.currency).includes(query);
            if (!choice.hidden) matches += 1;
        }
        empty.hidden = matches > 0;
    }

    trigger.addEventListener("click", () => dialog.showModal());
    dialog.addEventListener("close", () => {
        search.value = "";
        filterCurrencies();
        trigger.focus();
    });
    search.addEventListener("input", filterCurrencies);
    search.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            event.preventDefault();
            dialog.close();
            return;
        }
        if (event.key !== "ArrowDown") return;
        const firstAction = dialog.querySelector("[data-currency]:not([hidden]) button");
        if (firstAction) {
            event.preventDefault();
            firstAction.focus();
        }
    });
    if (dialog.dataset.open) dialog.showModal();
}

const currency = document.querySelector("#currency_code");
const amount = document.querySelector("#amount");

if (currency && amount) {
    function updateAmountConstraints() {
        const {step, max} = currency.selectedOptions[0]?.dataset ?? {};
        amount.min = step || "0";
        amount.max = max || "";
        amount.step = step || "any";
    }
    currency.addEventListener("change", updateAmountConstraints);
    updateAmountConstraints();
}
