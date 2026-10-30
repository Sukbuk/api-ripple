import { describe, expect, it } from "vitest";
import {
  describeSchedule,
  draftFromSchedule,
  healthLabel,
  scheduleFromDraft,
  validateDraft,
} from "./scheduleModel";

describe("schedule draft", () => {
  it("round-trips every shape the API stores", () => {
    for (const json of [
      null,
      { mode: "disabled" as const },
      { mode: "interval" as const, minutes: 60 },
      { mode: "cron" as const, expr: "0 6 * * *", tz: "Australia/Sydney" },
    ]) {
      expect(scheduleFromDraft(draftFromSchedule(json))).toEqual(json);
    }
  });

  it("inherit sends null so the API clears the override", () => {
    expect(scheduleFromDraft({ choice: "inherit", minutes: 60, expr: "", tz: "UTC" })).toBeNull();
  });

  it("rejects what the server would reject", () => {
    const d = draftFromSchedule({ mode: "interval", minutes: 60 });
    expect(validateDraft({ ...d, minutes: 5 })).toMatch(/15 minutes/);
    expect(validateDraft({ ...d, minutes: 15 })).toBeNull();
    const c = draftFromSchedule({ mode: "cron", expr: "0 6 * * *", tz: "UTC" });
    expect(validateDraft({ ...c, expr: "* * *" })).toMatch(/5 fields/);
    expect(validateDraft({ ...c, tz: " " })).toMatch(/time zone/);
    expect(validateDraft(c)).toBeNull();
  });

  it("says where a schedule comes from", () => {
    expect(describeSchedule({ mode: "interval", minutes: 120 }, "domain")).toBe(
      "Every 2 hour(s) (from domain)",
    );
    expect(describeSchedule(null, "none")).toBe("Not scheduled");
    expect(describeSchedule({ mode: "disabled" }, "source")).toBe("Off (from source)");
  });

  it("names every health state in words", () => {
    for (const h of ["healthy", "warning", "failing", "never_run", "disabled"]) {
      expect(healthLabel(h)).not.toBe(h);
    }
  });
});
