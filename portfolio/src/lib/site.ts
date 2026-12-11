export type ProjectCategory =
  | "Retrieval"
  | "Agents"
  | "MLOps"
  | "Tooling"
  | "Computer vision";

export type ProjectMotif =
  | "database"
  | "document"
  | "orbit"
  | "pipeline"
  | "shield"
  | "pixels";

export interface ArchitectureStep {
  readonly label: string;
  readonly title: string;
  readonly detail: string;
}

export interface Decision {
  readonly question: string;
  readonly choice: string;
  readonly tradeoff: string;
}

export interface Project {
  readonly slug: string;
  readonly title: string;
  readonly kicker: string;
  readonly summary: string;
  readonly description: string;
  readonly year: string;
  readonly category: ProjectCategory;
  readonly repo: string;
  readonly liveUrl?: string;
  readonly featured: boolean;
  readonly status: string;
  readonly role: string;
  readonly timeline: string;
  readonly problem: string;
  readonly approach: readonly string[];
  readonly architecture: readonly ArchitectureStep[];
  readonly decisions: readonly Decision[];
  readonly highlights: readonly { readonly title: string; readonly detail: string }[];
  readonly stack: readonly string[];
  readonly accent: string;
  readonly motif: ProjectMotif;
}

export interface Experience {
  readonly company: string;
  readonly role: string;
  readonly period: string;
  readonly location: string;
  readonly summary: string;
  readonly responsibilities: readonly string[];
  readonly stack: readonly string[];
  readonly current?: boolean;
}

export interface SkillGroup {
  readonly title: string;
  readonly description: string;
  readonly items: readonly string[];
  readonly signal: string;
}

const publicEmail = process.env.NEXT_PUBLIC_CONTACT_EMAIL?.trim() || null;
const githubUsername =
  process.env.NEXT_PUBLIC_GITHUB_USERNAME?.trim() || "Vedu36";
const siteUrl =
  process.env.NEXT_PUBLIC_SITE_URL?.trim() || "http://localhost:3000";
const linkedinUrl =
  process.env.NEXT_PUBLIC_LINKEDIN_URL?.trim() || null;
const xUrl = process.env.NEXT_PUBLIC_X_URL?.trim() || null;
const resumeUrl = process.env.NEXT_PUBLIC_RESUME_URL?.trim() || null;

export const site = {
  name: "Vedant Agarawal",
  shortName: "Vedant",
  initials: "VA",
  role: "AI Engineer",
  company: "Relay Human Cloud",
  headline: "I build AI systems that survive contact with reality.",
  intro:
    "AI engineer working across retrieval, agents, and the unglamorous engineering that makes intelligent software dependable. I care about clear boundaries, honest evaluation, and interfaces people actually enjoy using.",
  shortBio:
    "AI engineer at Relay Human Cloud. I turn ambiguous AI ideas into systems with clear contracts, visible failure modes, and a path to production.",
  location: "India · working globally",
  timezone: "Asia/Kolkata",
  availability: "Open to ambitious AI systems work",
  email: publicEmail,
  url: siteUrl,
  githubUsername,
  githubUrl: `https://github.com/${githubUsername}`,
  linkedinUrl,
  xUrl,
  resumeUrl,
  siteDescription:
    "Portfolio of Vedant Agarawal, an AI engineer building retrieval, agentic, and MCP systems with production discipline.",
  keywords: [
    "AI engineer",
    "retrieval augmented generation",
    "RAG",
    "AI agents",
    "Model Context Protocol",
    "MLOps",
    "Next.js portfolio",
  ],
} as const;

export const navigation = [
  { href: "/about", label: "About" },
  { href: "/experience", label: "Experience" },
  { href: "/skills", label: "Skills" },
  { href: "/projects", label: "Projects" },
  { href: "/resume", label: "Resume" },
] as const;

export const focusAreas = [
  "Retrieval systems",
  "Agentic workflows",
  "MCP tooling",
  "Evaluation",
  "Full-stack AI",
] as const;

export const projects: readonly Project[] = [
  {
    slug: "crm-sql-copilot",
    title: "CRM SQL Copilot",
    kicker: "Schema-aware question answering",
    summary:
      "A natural-language layer over a CRM database that retrieves the right schema context before writing and explaining SQL.",
    description:
      "Most text-to-SQL demos fail on real schemas. This system treats schema retrieval as the core problem: index tables, columns, samples, and relationships first, then generate SQL from a narrow, evidence-backed context window.",
    year: "2025",
    category: "Retrieval",
    repo: "SQL_RAG_ChatBot",
    featured: true,
    status: "Public build",
    role: "Design + engineering",
    timeline: "Independent build",
    problem:
      "A CRM schema is larger than a prompt and full of ambiguous names. Sending everything to a model is expensive, slow, and increases the chance of hallucinated joins.",
    approach: [
      "Index table metadata, column descriptions, sample values, and foreign-key relationships into a retrievable schema catalog.",
      "Resolve a question to candidate tables and columns before generating SQL, keeping the generation context small and inspectable.",
      "Generate SQL and a plain-language explanation so the result can be reviewed instead of blindly trusted.",
      "Keep the workflow read-oriented and make database boundaries explicit.",
    ],
    architecture: [
      {
        label: "01",
        title: "Schema extraction",
        detail:
          "Read tables, columns, keys, and relationships from the CRM database into a structured metadata layer.",
      },
      {
        label: "02",
        title: "Semantic index",
        detail:
          "Combine column descriptions, value samples, and table summaries so retrieval understands business vocabulary.",
      },
      {
        label: "03",
        title: "Context assembly",
        detail:
          "Retrieve a constrained set of tables and joins, then build a compact generation context.",
      },
      {
        label: "04",
        title: "SQL + explanation",
        detail:
          "Produce a query alongside a readable interpretation, giving the user a chance to catch mistakes.",
      },
    ],
    decisions: [
      {
        question: "Why retrieve schema instead of sending the full DDL?",
        choice:
          "Retrieve a task-specific subset of tables, columns, samples, and relationships.",
        tradeoff:
          "Retrieval can miss a relevant table. The system favors a focused context and an inspectable trail over an unbounded prompt.",
      },
      {
        question: "Why include sample values?",
        choice:
          "Samples help map vague user language to real categorical values and naming conventions.",
        tradeoff:
          "Samples must be handled carefully because they can contain sensitive business data.",
      },
      {
        question: "Why explain the query?",
        choice:
          "The generated SQL is exposed together with its interpretation.",
        tradeoff:
          "Explanations add latency, but they make the failure mode reviewable rather than invisible.",
      },
    ],
    highlights: [
      {
        title: "Schema-first retrieval",
        detail:
          "The retrieval layer is the product. Better context leads to more reliable SQL than a larger prompt.",
      },
      {
        title: "Reviewable output",
        detail:
          "Every answer includes the query and its intended meaning, keeping a human in the decision loop.",
      },
      {
        title: "Realistic dataset",
        detail:
          "Built against a CRM database with real tables, relationships, and the naming mess that makes schema grounding hard.",
      },
    ],
    stack: ["Python", "SQL", "Embeddings", "Retrieval", "CRM data"],
    accent: "#d9ff63",
    motif: "database",
  },
  {
    slug: "document-rag-assistant",
    title: "Document RAG Assistant",
    kicker: "Grounded answers, or none at all",
    summary:
      "Upload a document, ask a question, and get an answer grounded in the supplied material — with an explicit refusal when the evidence is missing.",
    description:
      "A complete RAG application: document parsing, chunking, sentence-transformer embeddings, FAISS retrieval, and an answer layer that is instructed to say when the source material does not contain the answer.",
    year: "2025",
    category: "Retrieval",
    repo: "Rag_Assignment",
    liveUrl: "https://huggingface.co/spaces/Vedag/New_Rag",
    featured: true,
    status: "Live demo",
    role: "End-to-end build",
    timeline: "Applied RAG build",
    problem:
      "A general-purpose model will confidently answer from memory even when the user needs an answer from a specific document. The product needs evidence, not improvisation.",
    approach: [
      "Accept TXT, PDF, CSV, and DOCX uploads and normalize them into clean text.",
      "Chunk documents, embed them with sentence-transformers, and store vectors in FAISS.",
      "Retrieve relevant passages for each question and keep the answer prompt tied to that context.",
      "Return an explicit “I don't have enough information” response when retrieval does not support an answer.",
    ],
    architecture: [
      {
        label: "01",
        title: "Ingestion",
        detail:
          "Parse mixed document formats into text and split them into retrieval-sized chunks.",
      },
      {
        label: "02",
        title: "Embedding",
        detail:
          "Encode chunks with all-mpnet-base-v2 and persist vectors in a FAISS index.",
      },
      {
        label: "03",
        title: "Retrieval",
        detail:
          "Find the passages most likely to contain the answer for the current question.",
      },
      {
        label: "04",
        title: "Grounded answer",
        detail:
          "Generate from retrieved context, with an explicit fallback when evidence is insufficient.",
      },
    ],
    decisions: [
      {
        question: "Why sentence-transformers and FAISS?",
        choice:
          "A small, self-contained retrieval stack that runs without a managed vector database.",
        tradeoff:
          "The index is local to the app. Scaling to many users would require a shared persistence and indexing layer.",
      },
      {
        question: "Why make refusal a first-class behavior?",
        choice:
          "The system prompt and response handling treat missing evidence as a valid outcome.",
        tradeoff:
          "Some useful answers will be withheld when retrieval is imperfect. That is the correct direction for document QA.",
      },
    ],
    highlights: [
      {
        title: "End-to-end pipeline",
        detail:
          "Parsing, chunking, embedding, vector search, and generation live in one runnable application.",
      },
      {
        title: "Evidence discipline",
        detail:
          "The prompt is designed around the supplied sources, not the model's general knowledge.",
      },
      {
        title: "Multiple formats",
        detail:
          "PDF, DOCX, CSV, and plain text are normalized into the same retrieval flow.",
      },
    ],
    stack: ["Python", "SentenceTransformers", "FAISS", "Gradio", "FastAPI", "Groq"],
    accent: "#9fb4ff",
    motif: "document",
  },
  {
    slug: "research-agent",
    title: "Research Agent",
    kicker: "Tool use with a narrow blast radius",
    summary:
      "An assistant that searches Wikipedia, ArXiv, and DuckDuckGo, summarizes long tool output, and keeps the final answer anchored to its sources.",
    description:
      "A practical exploration of agentic tool use: the model chooses from a small set of research tools, receives structured results, and compresses long outputs before composing an answer.",
    year: "2025",
    category: "Agents",
    repo: "Agentic_AI",
    featured: true,
    status: "Public build",
    role: "Agent design",
    timeline: "Research prototype",
    problem:
      "Research questions often need current or domain-specific information. A chat model alone cannot fetch it, and unbounded tool output quickly overwhelms the context window.",
    approach: [
      "Expose a deliberately small tool surface: Wikipedia, ArXiv, and DuckDuckGo.",
      "Let the model reason about which source is appropriate for the question.",
      "Summarize long tool responses before they reach the final answer step.",
      "Optionally vectorize useful text with MiniLM and save research notes.",
    ],
    architecture: [
      {
        label: "01",
        title: "Question",
        detail:
          "Receive a research question and decide whether external evidence is required.",
      },
      {
        label: "02",
        title: "Tool selection",
        detail:
          "Choose among encyclopedic, academic, and general web sources.",
      },
      {
        label: "03",
        title: "Summarize",
        detail:
          "Compress long results so the reasoning context stays useful and bounded.",
      },
      {
        label: "04",
        title: "Compose",
        detail:
          "Write the response from gathered evidence and optionally persist notes.",
      },
    ],
    decisions: [
      {
        question: "Why only three tools?",
        choice:
          "A narrow, legible tool surface is easier to reason about and easier to evaluate.",
        tradeoff:
          "Some questions need sources outside these three. The constraint is intentional for the prototype.",
      },
      {
        question: "Why summarize tool output?",
        choice:
          "Compress retrieved text before generation to keep the context focused.",
        tradeoff:
          "Summarization can remove nuance. The architecture keeps the original output available for follow-up.",
      },
    ],
    highlights: [
      {
        title: "Explicit tool boundary",
        detail:
          "The agent can only reach the integrations it is given, which makes behavior easier to audit.",
      },
      {
        title: "Long-context control",
        detail:
          "Tool responses are summarized before generation rather than dumped into the prompt.",
      },
      {
        title: "Source-aware research",
        detail:
          "Different tools are selected for different research needs instead of treating search as one undifferentiated call.",
      },
    ],
    stack: ["Jupyter", "Python", "Groq", "LangChain", "Wikipedia API", "ArXiv API"],
    accent: "#ffad7a",
    motif: "orbit",
  },
  {
    slug: "agentic-mlops-pipeline",
    title: "Agentic MLOps Pipeline",
    kicker: "A retraining loop with a decision trail",
    summary:
      "A LangGraph workflow that monitors model accuracy, asks an LLM whether drift warrants action, retrains with Optuna, and updates the deployed artifact.",
    description:
      "An experiment in applying agentic orchestration to MLOps. The interesting part is not automation for its own sake; it is encoding a retraining decision as a graph with visible branches, thresholds, and artifacts.",
    year: "2025",
    category: "MLOps",
    repo: "Breast-Cancer-Diagnosis-Prediction-with-MLOPs-Pipeline",
    featured: true,
    status: "Public build",
    role: "Pipeline design + implementation",
    timeline: "Applied MLOps build",
    problem:
      "A model that silently decays is worse than a model that fails loudly. Retraining should be triggered by evidence, not a calendar reminder.",
    approach: [
      "Model the workflow as a LangGraph state machine instead of a chain of hidden scripts.",
      "Compare live accuracy against a configured threshold to identify drift.",
      "Use an LLM as a decision aid for whether retraining should proceed.",
      "Tune, retrain, persist artifacts, and deploy as explicit workflow steps.",
    ],
    architecture: [
      {
        label: "01",
        title: "Monitor",
        detail:
          "Evaluate the current model and compare observed accuracy with the configured threshold.",
      },
      {
        label: "02",
        title: "Decide",
        detail:
          "Route the signal through a LangGraph branch and an LLM decision aid.",
      },
      {
        label: "03",
        title: "Tune + retrain",
        detail:
          "Run Optuna trials, train the selected configuration, and persist the model and scaler.",
      },
      {
        label: "04",
        title: "Deploy",
        detail:
          "Promote the retrained artifact and close the loop with an auditable state transition.",
      },
    ],
    decisions: [
      {
        question: "Why LangGraph?",
        choice:
          "The workflow has branches and state. A graph makes those transitions explicit and testable.",
        tradeoff:
          "More structure than a linear script, but far less ambiguity when something goes wrong.",
      },
      {
        question: "Why involve an LLM in the decision?",
        choice:
          "The experiment explores an agentic approval layer on top of a deterministic accuracy threshold.",
        tradeoff:
          "An LLM adds nondeterminism. A production system should keep a hard policy gate around any automated promotion.",
      },
      {
        question: "Why persist scaler and model together?",
        choice:
          "Inference must use the exact preprocessing state used during training.",
        tradeoff:
          "Artifacts must be versioned as a unit or evaluation becomes misleading.",
      },
    ],
    highlights: [
      {
        title: "Stateful orchestration",
        detail:
          "Each branch and artifact handoff is represented in the graph, not buried in script order.",
      },
      {
        title: "Drift as a trigger",
        detail:
          "Retraining is tied to measured model behavior rather than an arbitrary schedule.",
      },
      {
        title: "Reproducible artifacts",
        detail:
          "Model and scaler are stored together so evaluation and deployment use the same preprocessing assumptions.",
      },
    ],
    stack: ["Python", "LangGraph", "Optuna", "scikit-learn", "Groq", "Joblib"],
    accent: "#8fe8c1",
    motif: "pipeline",
  },
  {
    slug: "openmcp",
    title: "OpenMCP",
    kicker: "A safer tool plane for agents",
    summary:
      "An open-source foundation for exposing filesystem, Git, database, and terminal capabilities to agents through MCP contracts with deny-by-default policy.",
    description:
      "OpenMCP is an engineering foundation for MCP-based developer tooling. The current repository focuses on contracts, security posture, and architecture; the server and agent implementations are explicitly planned, not presented as shipped.",
    year: "2026",
    category: "Tooling",
    repo: "Open-MCP-Tool-Integration-Platform",
    featured: true,
    status: "Bootstrap",
    role: "Architecture + foundation",
    timeline: "Ongoing",
    problem:
      "Agents become useful when they can touch real development environments, but direct access to files, repositories, databases, and shells is dangerous without a controlled boundary.",
    approach: [
      "Make MCP the integration boundary rather than a set of ad-hoc internal functions.",
      "Separate the agent control plane from the tool plane.",
      "Declare capabilities per tool and route every invocation through policy.",
      "Treat file contents, command output, and database rows as untrusted input.",
    ],
    architecture: [
      {
        label: "01",
        title: "Contracts",
        detail:
          "Describe tools with explicit input and output schemas, capabilities, and risk metadata.",
      },
      {
        label: "02",
        title: "Policy",
        detail:
          "Deny by default and require an explicit decision before a tool executes.",
      },
      {
        label: "03",
        title: "Tool servers",
        detail:
          "Keep filesystem, Git, database, and terminal access in independently testable modules.",
      },
      {
        label: "04",
        title: "Observability",
        detail:
          "Record decisions and outcomes without logging sensitive payloads.",
      },
    ],
    decisions: [
      {
        question: "Why start with architecture and security?",
        choice:
          "Tool access is the riskiest part of an agent platform. Contracts and policy must exist before execution.",
        tradeoff:
          "The repository deliberately ships a foundation first. It does not claim working MCP servers yet.",
      },
      {
        question: "Why deny by default?",
        choice:
          "Every capability is requested explicitly and checked at the boundary.",
        tradeoff:
          "More configuration and friction, but a much smaller accidental blast radius.",
      },
    ],
    highlights: [
      {
        title: "Explicit current status",
        detail:
          "The project documents what is implemented and keeps planned capabilities clearly labeled.",
      },
      {
        title: "Security-first foundation",
        detail:
          "Path confinement, allowlists, output limits, and auditability are design requirements from the start.",
      },
      {
        title: "Local-first direction",
        detail:
          "Ollama is the planned inference provider; paid cloud services are not required.",
      },
    ],
    stack: ["Python", "MCP", "FastAPI", "Pydantic", "uv", "Ruff", "pytest"],
    accent: "#d9ff63",
    motif: "shield",
  },
  {
    slug: "super-resolution-gan",
    title: "Super-Resolution GAN",
    kicker: "Learning detail instead of smoothing it away",
    summary:
      "An SRGAN implementation that upscales images 2× with a VGG19 perceptual loss and a custom objective for sharper, more plausible detail.",
    description:
      "A computer-vision build focused on the training objective: perceptual and adversarial losses encourage texture that a pixel-only loss tends to blur out.",
    year: "2024",
    category: "Computer vision",
    repo: "Super-Resolution-Using-GAN",
    featured: false,
    status: "Notebook",
    role: "Model implementation",
    timeline: "Deep learning build",
    problem:
      "Simple upscaling minimizes pixel error but produces soft images. Perceptual quality needs an objective that rewards plausible structure.",
    approach: [
      "Pair a generator with a discriminator and train against adversarial feedback.",
      "Use VGG19 features for perceptual loss so activations, not only pixels, guide reconstruction.",
      "Combine content, perceptual, and adversarial terms with a custom loss.",
      "Train for 15 epochs and inspect visual quality alongside reconstruction behavior.",
    ],
    architecture: [
      {
        label: "01",
        title: "Low-res input",
        detail:
          "Serve degraded images as the generator input.",
      },
      {
        label: "02",
        title: "Generator",
        detail:
          "Learn a 2× upsampling transform that reconstructs structure and texture.",
      },
      {
        label: "03",
        title: "Discriminator",
        detail:
          "Push generated outputs toward the distribution of natural images.",
      },
      {
        label: "04",
        title: "Perceptual loss",
        detail:
          "Use VGG19 features to preserve semantic detail that pixel loss misses.",
      },
    ],
    decisions: [
      {
        question: "Why not optimize PSNR alone?",
        choice:
          "Use perceptual and adversarial objectives to favor plausible detail.",
        tradeoff:
          "Perceptual quality can improve while pixel-level similarity decreases.",
      },
      {
        question: "Why VGG19?",
        choice:
          "Its intermediate features provide a practical perceptual signal for reconstruction.",
        tradeoff:
          "It adds memory and compute to training.",
      },
    ],
    highlights: [
      {
        title: "Perceptual objective",
        detail:
          "The loss design is the core of the project: sharper outputs come from changing what the model is rewarded for.",
      },
      {
        title: "2× upscaling",
        detail:
          "A focused scale factor keeps the experiment small enough to inspect and iterate on.",
      },
      {
        title: "Visual evaluation",
        detail:
          "Outputs are compared visually because a single reconstruction metric does not capture perceived quality.",
      },
    ],
    stack: ["Python", "PyTorch", "GANs", "VGG19", "Computer vision"],
    accent: "#f2b8ff",
    motif: "pixels",
  },
];

export const experience: readonly Experience[] = [
  {
    company: "Relay Human Cloud",
    role: "AI Engineer",
    period: "Present",
    location: "Remote",
    summary:
      "Building AI applications that combine model behavior with the backend, interface, and evaluation work required to make them useful.",
    responsibilities: [
      "Design and build AI features spanning retrieval, orchestration, APIs, and front-end delivery.",
      "Translate ambiguous product requirements into scoped technical designs with explicit failure modes.",
      "Work across Python and TypeScript, keeping model behavior observable instead of magical.",
      "Review systems for security boundaries, data handling, and operational clarity.",
    ],
    stack: ["Python", "TypeScript", "LLM applications", "RAG", "APIs"],
    current: true,
  },
  {
    company: "Independent builds",
    role: "AI / ML Engineer",
    period: "Ongoing",
    location: "Self-directed",
    summary:
      "Public projects used to explore retrieval, tool-using agents, MLOps orchestration, and computer vision with working code and documented trade-offs.",
    responsibilities: [
      "Build end-to-end AI systems rather than isolated notebooks or demos.",
      "Practice evaluation-first development: define what good looks like before adding model complexity.",
      "Document architecture decisions, current status, and known limitations.",
      "Keep the stack local-first and free to run wherever possible.",
    ],
    stack: ["LangGraph", "FAISS", "Ollama", "PyTorch", "Next.js"],
  },
];

export const skillGroups: readonly SkillGroup[] = [
  {
    title: "AI systems",
    description:
      "Designing the boundary between model behavior, retrieved evidence, and application logic.",
    items: [
      "Retrieval-augmented generation",
      "Agentic workflows",
      "Tool calling",
      "Prompt and context design",
      "Evaluation design",
      "Local inference",
    ],
    signal: "01",
  },
  {
    title: "Engineering",
    description:
      "Building the services, interfaces, and feedback loops around the model.",
    items: [
      "Python",
      "TypeScript",
      "Next.js",
      "FastAPI",
      "REST APIs",
      "SQL",
      "Git",
      "Docker",
    ],
    signal: "02",
  },
  {
    title: "Data & ML",
    description:
      "Working with the data and training loops that make intelligent behavior possible.",
    items: [
      "scikit-learn",
      "PyTorch",
      "pandas",
      "Embeddings",
      "FAISS",
      "Optuna",
      "Model evaluation",
      "MLOps fundamentals",
    ],
    signal: "03",
  },
  {
    title: "Product craft",
    description:
      "Making complex systems legible, usable, and honest about their limits.",
    items: [
      "Interface design",
      "Information architecture",
      "Technical writing",
      "Accessibility",
      "Performance budgets",
      "Systems thinking",
    ],
    signal: "04",
  },
];

export const principles = [
  {
    number: "01",
    title: "Boundaries before intelligence",
    body: "A model is only as useful as the contracts around it. Permissions, schemas, and failure modes come first.",
  },
  {
    number: "02",
    title: "Evaluation is a product feature",
    body: "If the team cannot tell whether the system got better, it is not ready. Measure before adding complexity.",
  },
  {
    number: "03",
    title: "Make uncertainty visible",
    body: "Good AI interfaces show what the system used, what it ignored, and when it does not know enough to answer.",
  },
  {
    number: "04",
    title: "Local-first by default",
    body: "Useful systems should be runnable without a mandatory cloud dependency. Optional scale, not required lock-in.",
  },
] as const;

export const nowItems = [
  "Exploring secure MCP tool planes and policy-driven execution.",
  "Building retrieval systems that make their evidence inspectable.",
  "Improving evaluation loops for agentic and RAG workflows.",
] as const;

export const selectedProjectSlugs = projects
  .filter((project) => project.featured)
  .map((project) => project.slug);

export function getProject(slug: string): Project | undefined {
  return projects.find((project) => project.slug === slug);
}

export function getAdjacentProjects(slug: string) {
  const index = projects.findIndex((project) => project.slug === slug);
  if (index === -1) return { previous: undefined, next: undefined };
  return {
    previous: projects[(index - 1 + projects.length) % projects.length],
    next: projects[(index + 1) % projects.length],
  };
}

export function getProjectCategories(): ProjectCategory[] {
  return [...new Set(projects.map((project) => project.category))];
}
