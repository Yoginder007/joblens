import { ImageResponse } from "next/og";

/* The picture of a shared link. It is made once, when the site is built, so it must
 * not contain anything that changes, like the number of jobs. */
export const alt = "JobLens: see the jobs that match you";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function Image() {
  return new ImageResponse(
    (
      <div style={{
        width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "center",
        padding: 96, background: "#0a0a0a", color: "#fafafa",
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 28, fontSize: 44 }}>
          <div style={{ display: "flex", padding: 18, borderRadius: 20, background: "#fafafa" }}>
            <svg width="52" height="52" viewBox="0 0 24 24" fill="none" stroke="#0a0a0a" strokeWidth="2" strokeLinecap="round">
              <circle cx="11" cy="11" r="3" />
              <path d="M16.5 16.5L21 21" />
            </svg>
          </div>
          JobLens
        </div>
        <div style={{ marginTop: 56, fontSize: 84, lineHeight: 1.1, letterSpacing: -2 }}>See the jobs that match you.</div>
        <div style={{ marginTop: 32, fontSize: 34, color: "#a3a3a3" }}>
          Open engineering jobs in India, compared with your résumé.
        </div>
      </div>
    ),
    size
  );
}
