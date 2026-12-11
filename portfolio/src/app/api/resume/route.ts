import { buildResumePdf } from "@/lib/resume-pdf";
import { site } from "@/lib/site";

export const maxDuration = 30;

export async function GET() {
  try {
    const bytes = await buildResumePdf();
    const filename = `${site.name.replaceAll(" ", "-")}-Resume.pdf`;
    const body = new Uint8Array(bytes).buffer;

    return new Response(body, {
      headers: {
        "Content-Type": "application/pdf",
        "Content-Disposition": `attachment; filename="${filename}"`,
        "Content-Length": String(bytes.byteLength),
        "Cache-Control": "public, max-age=3600, s-maxage=86400",
      },
    });
  } catch {
    return Response.json(
      { error: "The resume PDF could not be generated." },
      { status: 500 },
    );
  }
}
