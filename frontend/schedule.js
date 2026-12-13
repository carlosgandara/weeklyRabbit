const goalForm = document.querySelector("#new form");
const target = goalForm.elements.targetValue;
function weeklyPreview() {
    const count = goalForm.querySelectorAll("[name=weekday]:checked").length;
    const unit = goalForm.elements.unit.value;
    const hours = unit === "hours" && count > 0;
    target.disabled = unit === "once";
    document.querySelector("#targetRow").hidden = target.disabled;
    target.min = target.step = hours ? "0.01" : "1";
    target.inputMode = hours ? "decimal" : "numeric";
    document.querySelector("#targetLabel").textContent = count ? "Daily target" : "Target";
    const preview = document.querySelector("#preview");
    if (!count) {
        preview.textContent = "No days selected · Flexible weekly target";
        return;
    }
    if (!target.disabled && (!target.value || !target.validity.valid)) {
        preview.textContent = "Enter a target for each selected day.";
        return;
    }
    const total = Math.round(target.valueAsNumber * 100) * count / 100;
    let result;
    if (hours) {
        const minutes = Math.round(total * 60 * 10) / 10;
        const h = Math.floor(minutes / 60);
        const m = +(minutes % 60).toFixed(1);
        result = [h && h + " hr", m && m + " min"].filter(Boolean).join(" ");
    } else if (target.disabled) {
        result = count + (count === 1 ? " day" : " days");
    } else {
        result = unit === "dollars" ? "$" + total : total + (unit === "count" ? "" : " " + unit);
    }
    preview.textContent = "Weekly target · " + result;
}
goalForm.addEventListener("input", weeklyPreview);
weeklyPreview();
