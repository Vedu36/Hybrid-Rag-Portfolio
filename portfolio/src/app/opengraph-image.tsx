import { ImageResponse } from "next/og";
import { site } from "@/lib/site";

export const alt = `${site.name} — ${site.role}`;
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpenGraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          background: "#060706",
          color: "#f2f2e9",
          padding: "72px",
          position: "relative",
          fontFamily: "sans-serif",
        }}
      >
        <div
          style={{
            position: "absolute",
            right: "-8%",
            top: "-20%",
            width: "620px",
            height: "620px",
            borderRadius: "999px",
            background:
              "radial-gradient(circle, rgba(217,255,99,0.18), transparent 68%)",
          }}
        />
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "16px",
            fontSize: "18px",
            letterSpacing: "0.16em",
            textTransform: "uppercase",
            color: "#9ba193",
          }}
        >
          <span
            style={{
              width: "10px",
              height: "10px",
              borderRadius: "999px",
              background: "#d9ff63",
            }}
          />
          {site.role} / {site.company}
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
          <div
            style={{
              fontSize: "76px",
              lineHeight: 1.02,
              letterSpacing: "-0.045em",
              maxWidth: "980px",
              display: "flex",
            }}
          >
            I build AI systems that survive contact with reality.
          </div>
          <div
            style={{
              fontSize: "24px",
              color: "#b7bcaf",
              maxWidth: "820px",
              lineHeight: 1.45,
            }}
          >
            Retrieval, agents, MCP tooling, and the engineering that makes
            intelligent software dependable.
          </div>
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            borderTop: "1px solid rgba(242,242,233,0.14)",
            paddingTop: "26px",
            fontSize: "20px",
            color: "#8d9386",
          }}
        >
          <span style={{ color: "#f2f2e9" }}>{site.name}</span>
          <span>github.com/{site.githubUsername}</span>
        </div>
      </div>
    ),
    size,
  );
}
