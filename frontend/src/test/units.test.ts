import { describe, expect, test } from "vitest";
import { href, parseRoute } from "@/hooks/useRoute";
import { basename, plural, relativeTime } from "@/services/format";

describe("routes", () => {
  test("project paths survive a round trip", () => {
    for (const path of ["/code/a b/c%d", "C:\\code\\app", "/código/#1"]) {
      expect(parseRoute(href("projects", path))).toEqual({ page: "projects", item: path });
    }
  });
  test("unknown or broken addresses open the overview", () => {
    expect(parseRoute("#/nope").page).toBe("overview");
    expect(parseRoute("#/projects/%E0%A4%A")).toEqual({ page: "projects", item: null });
  });
});

test("text formatting", () => {
  expect(plural(1, "check")).toBe("1 check");
  expect(plural(0, "check")).toBe("0 checks");
  expect(basename("C:\\code\\app")).toBe("app");
  expect(relativeTime(new Date().toISOString())).toBe("Just now");
});
