import { json } from '@sveltejs/kit';
import { env } from '$env/dynamic/private';

function getBase(code: string) {
	const base = env.FIREBASE_URL?.replace(/\/$/, '');
	if (!base) throw new Error('Missing FIREBASE_URL environment variable');
	return `${base}/devices/${encodeURIComponent(code)}`;
}

export async function GET({ url }) {
	const code = url.searchParams.get('code')?.trim().toUpperCase();
	if (!code) return json({ error: 'Device code required' }, { status: 400 });

	const res = await fetch(`${getBase(code)}.json`, { cache: 'no-store' });
	const data = await res.json();

	if (!data) return json({ error: 'Device not found' }, { status: 404 });
	return json(data);
}

export async function POST({ request }) {
	const body = await request.json();
	const code = body.code?.trim().toUpperCase();
	if (!code) return json({ error: 'Device code required' }, { status: 400 });

	const base = getBase(code);

	if (body.action === 'dispense') {
		const patchRes = await fetch(`${base}.json`, {
			method: 'PATCH',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ command: 'dispense' })
		});
		if (!patchRes.ok) return json({ error: 'Failed to send command' }, { status: 500 });

		await fetch(`${base}/logs.json`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({
				timestamp: new Date().toISOString(),
				source: 'Portal',
				message: 'Remote dispense requested from dashboard'
			})
		});

		return json({ ok: true, command: 'dispense' });
	}

	if (body.action === 'save_schedule') {
		const times = Array.isArray(body.times) ? body.times.filter(Boolean).sort() : [];
		const enabled = Boolean(body.enabled);
		const schedule = { enabled, times };

		const now = new Date();
		const nowHm = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
		const nextDose = enabled && times.length > 0 ? times.find((t: string) => t > nowHm) ?? times[0] : 'Manual';

		const patchRes = await fetch(`${base}.json`, {
			method: 'PATCH',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({
				schedule,
				next_dose: nextDose
			})
		});
		if (!patchRes.ok) return json({ error: 'Failed to save schedule' }, { status: 500 });

		await fetch(`${base}/logs.json`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({
				timestamp: new Date().toISOString(),
				source: 'Schedule',
				message: enabled
					? `Auto-schedule updated (${times.join(', ') || 'No times'})`
					: 'Auto-schedule paused'
			})
		});

		return json({ ok: true, schedule, next_dose: nextDose });
	}

	return json({ error: 'Invalid action' }, { status: 400 });
}