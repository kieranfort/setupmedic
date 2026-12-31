import base from "./playwright.config";

export default { ...base, testMatch: "capture.ts", workers: 3 };
