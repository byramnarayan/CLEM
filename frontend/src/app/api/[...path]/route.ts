/** The one door between the browser and FastAPI. Every address under /api goes through it. */
import { forward } from "@/server/gateway/forward";

export const dynamic = "force-dynamic";

export const GET = forward;
export const POST = forward;
