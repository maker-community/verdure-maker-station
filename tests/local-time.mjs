import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";

const script = readFileSync(new URL("../Web/wwwroot/local-time.js", import.meta.url), "utf8");
for (const [zone, iso, precision, expected] of [
    ["Asia/Shanghai", "2026-12-31T16:02:03.0000000Z", "date", "2027-01-01 UTC+08:00"],
    ["Asia/Kathmandu", "2026-01-01T00:00:00.000Z", "minute", "2026-01-01 05:45 UTC+05:45"],
    ["America/New_York", "2026-07-01T01:00:02Z", "second", "2026-06-30 21:00:02 UTC-04:00"],
    ["America/New_York", "2026-01-01T01:00:02Z", "minute", "2025-12-31 20:00 UTC-05:00"],
    ["UTC", "invalid", "minute", "fallback"]
]) {
    test(zone + " " + iso, () => {
        const old = process.env.TZ;
        try {
            process.env.TZ = zone;
            const node = {dateTime:iso, dataset:{localTime:precision}, textContent:"fallback"};
            runInNewContext(script, {document:{querySelectorAll:()=>[node]}});
            assert.equal(node.textContent, expected);
            assert.equal(node.dateTime, iso);
            if (iso === "invalid") assert.equal(node.title, undefined);
            else {
                const utc = new Date(iso).toISOString().slice(0, 19).replace("T", " ");
                assert.equal(node.title, Intl.DateTimeFormat().resolvedOptions().timeZone + " · " + utc + " UTC");
            }
        } finally {
            if (old === undefined) delete process.env.TZ;
            else process.env.TZ = old;
        }
    });
}
