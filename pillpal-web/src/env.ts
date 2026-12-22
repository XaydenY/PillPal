import { defineEnvVars } from '@sveltejs/kit/env';

export const variables = defineEnvVars({
	FIREBASE_URL: {
		description: 'Base URL for the PillPal Firebase Realtime Database.'
	}
});
