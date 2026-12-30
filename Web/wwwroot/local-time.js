const pad = n => String(n).padStart(2, "0");
const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
for (const node of document.querySelectorAll("time[data-local-time]")) {
    const d = new Date(node.dateTime);
    if (!Number.isFinite(d.getTime())) continue;

    const offset = -d.getTimezoneOffset();
    const zone = "UTC" + (offset >= 0 ? "+" : "-") +
        pad(Math.floor(Math.abs(offset) / 60)) + ":" + pad(Math.abs(offset) % 60);
    let text = [d.getFullYear(), pad(d.getMonth() + 1), pad(d.getDate())].join("-");
    if (node.dataset.localTime !== "date") {
        text += " " + pad(d.getHours()) + ":" + pad(d.getMinutes());
        if (node.dataset.localTime === "second") text += ":" + pad(d.getSeconds());
    }
    const utc = d.toISOString().slice(0, 19).replace("T", " ") + " UTC";
    node.title = timeZone ? timeZone + " · " + utc : utc;
    node.textContent = text + " " + zone;
}
