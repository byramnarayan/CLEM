/** Shapes that match backend/app/api/routes/auth.py. */
/** The shapes the server sends. They match backend/app/api/views. */
export interface Person { id: number; name: string; role: string; username: string; role_name?: string }

export interface Me extends Person { role_name: string; may: string[]; timezone: string }
