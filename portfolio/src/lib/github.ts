import { cache } from "react";
import { site } from "@/lib/site";

export interface GitHubProfile {
  login: string;
  name: string | null;
  avatarUrl: string;
  bio: string | null;
  company: string | null;
  location: string | null;
  publicRepos: number;
  followers: number;
  following: number;
  htmlUrl: string;
  createdAt: string;
}

export interface GitHubRepo {
  name: string;
  fullName: string;
  description: string | null;
  language: string | null;
  stars: number;
  forks: number;
  issues: number;
  url: string;
  homepage: string | null;
  updatedAt: string;
  pushedAt: string | null;
  topics: string[];
  archived: boolean;
  fork: boolean;
}

export interface GitHubSnapshot {
  ok: boolean;
  username: string;
  fetchedAt: string;
  profile: GitHubProfile | null;
  repos: GitHubRepo[];
  totalStars: number;
  error?: string;
}

interface RawProfile {
  login: string;
  name: string | null;
  avatar_url: string;
  bio: string | null;
  company: string | null;
  location: string | null;
  public_repos: number;
  followers: number;
  following: number;
  html_url: string;
  created_at: string;
}

interface RawRepo {
  name: string;
  full_name: string;
  description: string | null;
  language: string | null;
  stargazers_count: number;
  forks_count: number;
  open_issues_count: number;
  html_url: string;
  homepage: string | null;
  updated_at: string;
  pushed_at: string | null;
  topics?: string[];
  archived: boolean;
  fork: boolean;
}

function githubHeaders(): HeadersInit {
  const headers: Record<string, string> = {
    Accept: "application/vnd.github+json",
    "User-Agent": `${site.name.replaceAll(" ", "-")}-portfolio`,
    "X-GitHub-Api-Version": "2022-11-28",
  };

  if (process.env.GITHUB_TOKEN) {
    headers.Authorization = `Bearer ${process.env.GITHUB_TOKEN}`;
  }

  return headers;
}

function mapRepo(repo: RawRepo): GitHubRepo {
  return {
    name: repo.name,
    fullName: repo.full_name,
    description: repo.description,
    language: repo.language,
    stars: repo.stargazers_count,
    forks: repo.forks_count,
    issues: repo.open_issues_count,
    url: repo.html_url,
    homepage: repo.homepage,
    updatedAt: repo.updated_at,
    pushedAt: repo.pushed_at,
    topics: repo.topics ?? [],
    archived: repo.archived,
    fork: repo.fork,
  };
}

export const getGitHubSnapshot = cache(async function getGitHubSnapshot(): Promise<GitHubSnapshot> {
  const username = site.githubUsername;
  const fetchedAt = new Date().toISOString();

  try {
    const [profileResponse, reposResponse] = await Promise.all([
      fetch(`https://api.github.com/users/${username}`, {
        headers: githubHeaders(),
        signal: AbortSignal.timeout(8_000),
        next: { revalidate: 3600, tags: ["github"] },
      }),
      fetch(
        `https://api.github.com/users/${username}/repos?per_page=100&sort=updated&type=owner`,
        {
          headers: githubHeaders(),
          signal: AbortSignal.timeout(8_000),
          next: { revalidate: 3600, tags: ["github"] },
        },
      ),
    ]);

    if (!profileResponse.ok || !reposResponse.ok) {
      throw new Error(
        `GitHub returned ${profileResponse.status}/${reposResponse.status}`,
      );
    }

    const profile = (await profileResponse.json()) as RawProfile;
    const rawRepos = (await reposResponse.json()) as RawRepo[];
    const repos = rawRepos
      .filter((repo) => !repo.fork && !repo.archived)
      .map(mapRepo);

    return {
      ok: true,
      username,
      fetchedAt,
      profile: {
        login: profile.login,
        name: profile.name,
        avatarUrl: profile.avatar_url,
        bio: profile.bio,
        company: profile.company,
        location: profile.location,
        publicRepos: profile.public_repos,
        followers: profile.followers,
        following: profile.following,
        htmlUrl: profile.html_url,
        createdAt: profile.created_at,
      },
      repos,
      totalStars: repos.reduce((total, repo) => total + repo.stars, 0),
    };
  } catch (error) {
    return {
      ok: false,
      username,
      fetchedAt,
      profile: null,
      repos: [],
      totalStars: 0,
      error:
        error instanceof Error
          ? error.message
          : "GitHub data could not be loaded.",
    };
  }
});

export const getGitHubRepo = cache(async function getGitHubRepo(
  repoName: string,
): Promise<GitHubRepo | null> {
  try {
    const response = await fetch(
      `https://api.github.com/repos/${site.githubUsername}/${repoName}`,
      {
        headers: githubHeaders(),
        signal: AbortSignal.timeout(8_000),
        next: { revalidate: 3600, tags: ["github", `github-${repoName}`] },
      },
    );

    if (!response.ok) return null;
    return mapRepo((await response.json()) as RawRepo);
  } catch {
    return null;
  }
});

export interface GitHubDiagnostics {
  ok: boolean;
  latencyMs: number;
  status: number;
  limit?: number;
  remaining?: number;
  error?: string;
}

export async function probeGitHub(): Promise<GitHubDiagnostics> {
  const started = performance.now();

  try {
    const response = await fetch("https://api.github.com/rate_limit", {
      headers: githubHeaders(),
      cache: "no-store",
      signal: AbortSignal.timeout(8_000),
    });
    const latencyMs = Math.round(performance.now() - started);

    if (!response.ok) {
      return {
        ok: false,
        latencyMs,
        status: response.status,
        error: `GitHub returned HTTP ${response.status}.`,
      };
    }

    const data = (await response.json()) as {
      rate?: { limit?: number; remaining?: number };
    };

    return {
      ok: true,
      latencyMs,
      status: response.status,
      limit: data.rate?.limit,
      remaining: data.rate?.remaining,
    };
  } catch (error) {
    return {
      ok: false,
      latencyMs: Math.round(performance.now() - started),
      status: 0,
      error:
        error instanceof Error ? error.message : "GitHub probe failed.",
    };
  }
}
