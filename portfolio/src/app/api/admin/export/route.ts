import { getAdminSession } from "@/lib/auth";
import { experience, projects, site, skillGroups } from "@/lib/site";

export async function GET() {
  const session = await getAdminSession();
  if (!session) {
    return Response.json({ error: "Unauthorized." }, { status: 401 });
  }

  const snapshot = {
    exportedAt: new Date().toISOString(),
    site,
    projects,
    experience,
    skillGroups,
  };

  return new Response(JSON.stringify(snapshot, null, 2), {
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Content-Disposition": 'attachment; filename="portfolio-content.json"',
      "Cache-Control": "no-store",
    },
  });
}
