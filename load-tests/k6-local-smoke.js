import http from "k6/http";
import { check, sleep } from "k6";


const baseUrl = __ENV.BASE_URL || "http://127.0.0.1:8080";
const loopbackUrl = /^http:\/\/(?:127\.0\.0\.1|localhost|\[::1\])(?::\d+)?$/;

if (!loopbackUrl.test(baseUrl)) {
  throw new Error("This smoke test is restricted to an HTTP loopback URL with no path, query, or fragment.");
}

export const options = {
  vus: 5,
  duration: "30s",
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<500"],
  },
};

export default function () {
  const response = http.get(`${baseUrl}/api/v1/events`, {
    headers: { Accept: "application/json" },
  });
  check(response, { "events endpoint responds successfully": (result) => result.status === 200 });
  sleep(1);
}