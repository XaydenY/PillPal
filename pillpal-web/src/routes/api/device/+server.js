import { json } from '@sveltejs/kit';
import { env } from '$env/dynamic/private';

function getEndpoint(code) {
	const base = env.FIREBASE_URL?.replace(/\/$/, '');
	if (!base) throw new Error('Missing FIREBASE_URL environment variable');
	return `${base}/devices/${encodeURIComponent(code)}.json`;
}

// GET /api/device?code=CC-4821
export async function GET({ url }) {
	const code = url.searchParams.get('code')?.trim().toUpperCase();
	if (!code) return json({ error: 'Device code required' }, { status: 400 });

	const res = await fetch(getEndpoint(code));
	const data = await res.json();

	if (!data) return json({ error: 'Device not found' }, { status: 404 });
	return json(data);
}

// POST /api/device  { code: "CC-4821" }
export async function POST({ request }) {
	const { code } = await request.json();
	const cleanCode = code?.trim().toUpperCase();
	if (!cleanCode) return json({ error: 'Device code required' }, { status: 400 });

	const res = await fetch(getEndpoint(cleanCode), {
		method: 'PATCH',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ command: 'dispense' })
	});

	if (!res.ok) return json({ error: 'Failed to send dispense command' }, { status: 500 });
	return json({ ok: true, command: 'dispense' });
}