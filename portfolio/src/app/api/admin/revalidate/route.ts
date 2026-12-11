import { revalidatePath, revalidateTag } from "next/cache";
import { NextResponse } from "next/server";
import { getAdminSession } from "@/lib/auth";
import { reloadBackendContent } from "@/lib/api/server";
import { checkRateLimit, getClientKey } from "@/lib/rate-limit";

export async function POST(request: Request) {
  const session = await getAdminSession();
  if (!session) {
    return NextResponse.json({ error: "Unauthorized." }, { status: 401 });
  }

  const limit = checkRateLimit(
    getClientKey(request, "admin-revalidate"),
    6,
    60_000,
  );
  if (!limit.allowed) {
    return NextResponse.json(
      { error: "Revalidation is rate limited. Wait a minute." },
      { status: 429 },
    );
  }

  revalidateTag("github", "max");
  revalidatePath("/");
  revalidatePath("/projects");
  revalidatePath("/projects/[slug]", "page");
  revalidatePath("/about");
  revalidatePath("/admin");

  const aiContent = await reloadBackendContent();

  return NextResponse.json({
    ok: true,
    revalidatedAt: new Date().toISOString(),
    aiContent: aiContent.ok
      ? { reloaded: true, content: aiContent.content }
      : { reloaded: false, error: aiContent.error },
  });
}
