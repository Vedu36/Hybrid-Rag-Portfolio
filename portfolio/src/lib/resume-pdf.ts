import {
  PDFDocument,
  StandardFonts,
  rgb,
  type PDFFont,
  type PDFPage,
} from "pdf-lib";
import {
  experience,
  projects,
  site,
  skillGroups,
} from "@/lib/site";

const PAGE_WIDTH = 595.28;
const PAGE_HEIGHT = 841.89;
const MARGIN = 48;
const CONTENT_WIDTH = PAGE_WIDTH - MARGIN * 2;
const INK = rgb(0.055, 0.063, 0.047);
const MUTED = rgb(0.36, 0.39, 0.33);
const ACCENT = rgb(0.62, 0.74, 0.2);

function clean(value: string): string {
  return value
    .replace(/[—–]/g, "-")
    .replace(/[“”]/g, '"')
    .replace(/[‘’]/g, "'")
    .replace(/…/g, "...")
    .replace(/×/g, "x")
    .replace(/·/g, "|")
    .replace(/→/g, "->")
    .replace(/[^\x20-\x7E\n]/g, "");
}

function wrapText(
  text: string,
  font: PDFFont,
  size: number,
  maxWidth: number,
  maxLines?: number,
): string[] {
  const normalized = clean(text).replace(/\s+/g, " ").trim();
  if (!normalized) return [];

  const words = normalized.split(" ");
  const lines: string[] = [];
  let current = "";

  for (const word of words) {
    const candidate = current ? `${current} ${word}` : word;
    if (font.widthOfTextAtSize(candidate, size) <= maxWidth) {
      current = candidate;
      continue;
    }

    if (current) lines.push(current);
    current = word;
  }

  if (current) lines.push(current);
  if (!maxLines || lines.length <= maxLines) return lines;

  const clipped = lines.slice(0, maxLines);
  let last = clipped[maxLines - 1] ?? "";
  while (
    last.length > 1 &&
    font.widthOfTextAtSize(`${last}...`, size) > maxWidth
  ) {
    last = last.slice(0, -1);
  }
  clipped[maxLines - 1] = `${last}...`;
  return clipped;
}

export async function buildResumePdf(): Promise<Uint8Array> {
  const doc = await PDFDocument.create();
  doc.setTitle(`${site.name} - ${site.role} Resume`);
  doc.setAuthor(site.name);
  doc.setSubject(site.siteDescription);
  doc.setCreator(`${site.name} portfolio`);
  doc.setProducer("pdf-lib");
  doc.setCreationDate(new Date());

  const regular = await doc.embedFont(StandardFonts.Helvetica);
  const bold = await doc.embedFont(StandardFonts.HelveticaBold);
  const italic = await doc.embedFont(StandardFonts.HelveticaOblique);

  let page = doc.addPage([PAGE_WIDTH, PAGE_HEIGHT]);
  let y = PAGE_HEIGHT - MARGIN;

  const newPage = () => {
    page = doc.addPage([PAGE_WIDTH, PAGE_HEIGHT]);
    y = PAGE_HEIGHT - MARGIN;
  };

  const ensureSpace = (needed: number) => {
    if (y - needed < MARGIN + 24) newPage();
  };

  const drawText = (
    text: string,
    options: {
      font?: PDFFont;
      size?: number;
      color?: ReturnType<typeof rgb>;
      x?: number;
      lineHeight?: number;
      maxWidth?: number;
      maxLines?: number;
    } = {},
  ) => {
    const font = options.font ?? regular;
    const size = options.size ?? 9.5;
    const color = options.color ?? INK;
    const x = options.x ?? MARGIN;
    const maxWidth = options.maxWidth ?? CONTENT_WIDTH;
    const lines = wrapText(text, font, size, maxWidth, options.maxLines);
    const lineHeight = options.lineHeight ?? size * 1.42;

    ensureSpace(lines.length * lineHeight);
    for (const line of lines) {
      page.drawText(line, { x, y, size, font, color });
      y -= lineHeight;
    }
  };

  const section = (title: string) => {
    ensureSpace(38);
    y -= 14;
    page.drawLine({
      start: { x: MARGIN, y: y + 8 },
      end: { x: PAGE_WIDTH - MARGIN, y: y + 8 },
      thickness: 0.6,
      color: rgb(0.86, 0.87, 0.83),
    });
    page.drawText(clean(title.toUpperCase()), {
      x: MARGIN,
      y,
      size: 8,
      font: bold,
      color: ACCENT,
    });
    y -= 18;
  };

  // Header
  drawText(site.name, {
    font: bold,
    size: 28,
    lineHeight: 32,
  });
  y -= 2;
  drawText(`${site.role} / ${site.company}`, {
    font: regular,
    size: 11,
    color: MUTED,
    lineHeight: 16,
  });
  y -= 4;

  const contact = [
    site.location,
    site.email ?? site.githubUrl,
    site.githubUrl,
    site.url,
  ]
    .filter(Boolean)
    .join("   |   ");
  drawText(contact, {
    size: 8,
    color: MUTED,
    lineHeight: 12,
  });

  y -= 10;
  drawText(site.shortBio, {
    font: italic,
    size: 9.5,
    color: MUTED,
    lineHeight: 14,
    maxLines: 3,
  });

  // Experience
  section("Experience");
  for (const role of experience) {
    ensureSpace(64);
    drawText(`${role.role} / ${role.company}`, {
      font: bold,
      size: 10.5,
      lineHeight: 14,
    });
    drawText(`${role.period}   |   ${role.location}`, {
      size: 8,
      color: MUTED,
      lineHeight: 12,
    });
    drawText(role.summary, {
      size: 9,
      color: MUTED,
      lineHeight: 13,
      maxLines: 2,
    });
    for (const responsibility of role.responsibilities.slice(0, 3)) {
      const before = y;
      page.drawText("-", {
        x: MARGIN + 2,
        y,
        size: 9,
        font: regular,
        color: ACCENT,
      });
      drawText(responsibility, {
        x: MARGIN + 12,
        maxWidth: CONTENT_WIDTH - 12,
        size: 8.8,
        lineHeight: 12.5,
        maxLines: 2,
      });
      if (y === before) y -= 12.5;
    }
    y -= 6;
  }

  // Selected projects
  section("Selected Projects");
  for (const project of projects.filter((item) => item.featured).slice(0, 4)) {
    ensureSpace(52);
    drawText(project.title, {
      font: bold,
      size: 10,
      lineHeight: 13,
    });
    drawText(
      `${project.category} / ${project.year} / github.com/${site.githubUsername}/${project.repo}`,
      {
        size: 7.6,
        color: MUTED,
        lineHeight: 11,
      },
    );
    drawText(project.summary, {
      size: 8.8,
      lineHeight: 12.5,
      maxLines: 2,
    });
    drawText(`Stack: ${project.stack.join(", ")}`, {
      size: 7.8,
      color: MUTED,
      lineHeight: 11,
      maxLines: 1,
    });
    y -= 5;
  }

  // Skills
  section("Capabilities");
  for (const group of skillGroups) {
    ensureSpace(36);
    drawText(group.title, {
      font: bold,
      size: 9,
      lineHeight: 12,
    });
    drawText(group.items.join(", "), {
      size: 8.6,
      color: MUTED,
      lineHeight: 12,
      maxLines: 2,
    });
    y -= 4;
  }

  // Footer with page numbers
  const pages = doc.getPages();
  pages.forEach((pdfPage: PDFPage, index: number) => {
    pdfPage.drawText(
      clean(`${site.name} / ${site.url} / ${index + 1} of ${pages.length}`),
      {
        x: MARGIN,
        y: 24,
        size: 7,
        font: regular,
        color: rgb(0.55, 0.57, 0.52),
      },
    );
  });

  return doc.save();
}
