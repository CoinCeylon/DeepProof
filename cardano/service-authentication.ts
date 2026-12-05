import { createHash, timingSafeEqual } from "node:crypto";

import type {
  Request,
  Response,
  NextFunction
} from "express";

const TOKEN_PATTERN = /^[A-Za-z0-9_-]{32,256}$/;

function digest(value: string): Buffer {
  return createHash("sha256")
    .update(value, "utf8")
    .digest();
}

export function requireCardanoServiceAuthentication(
  req: Request,
  res: Response,
  next: NextFunction
): void {

  res.setHeader("Cache-Control", "no-store");

  const expected =
    process.env.DEEPPROOF_CARDANO_SERVICE_TOKEN;

  if (
    typeof expected !== "string" ||
    !TOKEN_PATTERN.test(expected)
  ) {
    res.status(503).json({
      error: "SERVICE_AUTHENTICATION_UNAVAILABLE",
      retryable: false
    });
    return;
  }

  const authorization = req.headers.authorization;

  // Reject duplicate Authorization fields rather than
  // relying on Node's normalized header selection.
  const rawHeaders = req.rawHeaders ?? [];

  let authorizationCount = 0;

  for (let i = 0; i < rawHeaders.length; i += 2) {
    if (rawHeaders[i].toLowerCase() === "authorization") {
      authorizationCount++;
    }
  }

  if (
    authorizationCount > 1 ||
    typeof authorization !== "string" ||
    !authorization.startsWith("Bearer ")
  ) {
    res.setHeader("WWW-Authenticate", "Bearer");

    res.status(401).json({
      error: "SERVICE_AUTHENTICATION_REQUIRED",
      retryable: false
    });
    return;
  }

  const supplied = authorization.slice(7);

  if (
    !TOKEN_PATTERN.test(supplied) ||
    !timingSafeEqual(
      digest(expected),
      digest(supplied)
    )
  ) {
    res.setHeader("WWW-Authenticate", "Bearer");

    res.status(401).json({
      error: "SERVICE_AUTHENTICATION_REQUIRED",
      retryable: false
    });
    return;
  }

  next();
}