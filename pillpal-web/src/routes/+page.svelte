<script>
	import { onMount } from 'svelte';

	const TOTAL_SLOTS = 14;
	const SLOTS = Array.from({ length: TOTAL_SLOTS }, (_, i) => i + 1);

	let deviceCode = $state('');
	let savedCode = $state('');
	let currentSlot = $state(null);
	let nextDose = $state('--');
	let command = $state('idle');
	let statusMsg = $state('');
	let errorMsg = $state('');
	let busy = $state(false);
	let lastSynced = $state('');
	let pollTimer;

	onMount(() => {
		const stored = localStorage.getItem('pillpal_code');
		if (stored) {
			savedCode = stored;
			deviceCode = stored;
			startPolling();
		}
		return () => clearInterval(pollTimer);
	});

	async function fetchStatus() {
		if (!savedCode) return;
		try {
			const res = await fetch(`/api/device?code=${encodeURIComponent(savedCode)}`);
			const data = await res.json();
			if (!res.ok) {
				errorMsg = data.error || 'Could not reach PillPal.';
				return;
			}
			errorMsg = '';
			currentSlot = Number(data.current_slot);
			nextDose = data.next_dose ?? 'Not set';
			command = data.command ?? 'idle';
			lastSynced = new Date().toLocaleTimeString([], {
				hour: '2-digit',
				minute: '2-digit',
				second: '2-digit'
			});
		} catch {
			errorMsg = 'Network error while checking device.';
		}
	}

	function startPolling() {
		clearInterval(pollTimer);
		fetchStatus();
		pollTimer = setInterval(fetchStatus, 2000);
	}

	function connectDevice(e) {
		e.preventDefault();
		const clean = deviceCode.trim().toUpperCase();
		if (!clean) return;
		savedCode = clean;
		localStorage.setItem('pillpal_code', clean);
		statusMsg = '';
		errorMsg = '';
		startPolling();
	}

	function disconnectDevice() {
		clearInterval(pollTimer);
		localStorage.removeItem('pillpal_code');
		savedCode = '';
		currentSlot = null;
		nextDose = '--';
		command = 'idle';
		statusMsg = '';
		errorMsg = '';
		lastSynced = '';
	}

	async function triggerDispense() {
		if (!savedCode || busy || command === 'dispense') return;
		busy = true;
		statusMsg = 'Sending dispense signal...';
		errorMsg = '';

		try {
			const res = await fetch('/api/device', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ code: savedCode })
			});
			if (!res.ok) {
				errorMsg = 'Failed to trigger dispense.';
				statusMsg = '';
			} else {
				command = 'dispense';
				statusMsg = 'Rotating carousel to the next slot...';
			}
		} catch {
			errorMsg = 'Network error sending command.';
			statusMsg = '';
		} finally {
			busy = false;
		}
	}

	// Calculate dot positions around the SVG carousel ring
	function getSlotPos(slotNum, radius = 64) {
		const angle = ((slotNum - 1) / TOTAL_SLOTS) * Math.PI * 2 - Math.PI / 2;
		return {
			x: 80 + radius * Math.cos(angle),
			y: 80 + radius * Math.sin(angle)
		};
	}
</script>

<div class="min-h-screen bg-gradient-to-br from-teal-50 via-slate-50 to-emerald-50 text-slate-800 px-4 py-10 flex items-center justify-center">
	<main class="w-full max-w-md space-y-6">
		<!-- Brand Header -->
		<header class="text-center space-y-1.5">
			<div class="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-teal-600 text-white shadow-lg shadow-teal-600/25 mb-1">
				<svg class="w-8 h-8" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
					<path stroke-linecap="round" stroke-linejoin="round" d="M10.5 21H5.25A2.25 2.25 0 013 18.75V5.25A2.25 2.25 0 015.25 3h13.5A2.25 2.25 0 0121 5.25v5.25m-6.75 6.75h7.5m-3.75-3.75v7.5" />
				</svg>
			</div>
			<h1 class="text-3xl font-extrabold tracking-tight text-slate-900">PillPal</h1>
			<p class="text-sm font-medium text-slate-500">Remote Caregiver Dashboard</p>
		</header>

		{#if !savedCode}
			<!-- Pairing Card -->
			<form
				onsubmit={connectDevice}
				class="bg-white/90 backdrop-blur border border-slate-200/80 rounded-3xl shadow-xl shadow-slate-200/60 p-7 space-y-5"
			>
				<div class="space-y-1">
					<h2 class="text-lg font-bold text-slate-900">Connect your dispenser</h2>
					<p class="text-sm text-slate-500">
						Enter the pairing code from your PillPal device to monitor slots and dispense remotely.
					</p>
				</div>

				<div class="space-y-2">
					<label for="code" class="block text-sm font-semibold text-slate-700">
						Device Code
					</label>
					<input
						id="code"
						type="text"
						placeholder="e.g. CC-4821"
						bind:value={deviceCode}
						required
						class="w-full px-4 py-3.5 rounded-xl border border-slate-300 bg-slate-50 text-lg font-semibold uppercase tracking-wider text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500 focus:bg-white transition"
					/>
				</div>

				<button
					type="submit"
					class="w-full py-3.5 px-5 rounded-xl bg-teal-600 hover:bg-teal-700 active:scale-[0.99] text-white font-bold text-base shadow-lg shadow-teal-600/25 transition cursor-pointer"
				>
					Connect Device
				</button>
			</form>
		{:else}
			<!-- Active Dashboard Card -->
			<section class="bg-white/95 backdrop-blur border border-slate-200/80 rounded-3xl shadow-xl shadow-slate-200/60 p-6 space-y-6">
				<!-- Top Status Bar -->
				<div class="flex items-center justify-between">
					<div class="inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-bold tracking-wide uppercase {errorMsg ? 'bg-red-50 text-red-700 border border-red-200' : command === 'dispense' ? 'bg-amber-50 text-amber-700 border border-amber-200' : 'bg-teal-50 text-teal-700 border border-teal-200'}">
						<span class="w-2 h-2 rounded-full {errorMsg ? 'bg-red-500' : command === 'dispense' ? 'bg-amber-500 animate-ping' : 'bg-emerald-500 animate-pulse'}"></span>
						{savedCode}
					</div>
					<button
						onclick={disconnectDevice}
						class="text-xs font-semibold text-slate-400 hover:text-slate-700 underline underline-offset-2 transition cursor-pointer"
					>
						Switch device
					</button>
				</div>

				<!-- Visual 14-Slot Carousel Ring -->
				<div class="flex flex-col items-center justify-center py-2">
					<div class="relative w-44 h-44 flex items-center justify-center">
						<svg viewBox="0 0 160 160" class="w-full h-full">
							<!-- Base ring track -->
							<circle cx="80" cy="80" r="64" fill="none" stroke="#e2e8f0" stroke-width="6" />
							<!-- Individual slot markers -->
							{#each SLOTS as slot}
								{@const pos = getSlotPos(slot)}
								{@const isActive = currentSlot === slot}
								<circle
									cx={pos.x}
									cy={pos.y}
									r={isActive ? 9 : 5.5}
									class="transition-all duration-300 {isActive ? 'fill-teal-600' : 'fill-slate-200'}"
								/>
							{/each}
						</svg>
						<!-- Center slot readout -->
						<div class="absolute inset-0 flex flex-col items-center justify-center text-center">
							<span class="text-xs font-semibold uppercase tracking-wider text-slate-400">Slot</span>
							<span class="text-4xl font-extrabold text-slate-900 tabular-nums">
								{currentSlot ?? '--'}
							</span>
							<span class="text-xs font-medium text-slate-400">of {TOTAL_SLOTS}</span>
						</div>
					</div>
				</div>

				<!-- Info Tiles -->
				<div class="grid grid-cols-2 gap-3">
					<div class="rounded-2xl bg-slate-50 border border-slate-100 p-4 text-center">
						<span class="block text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">
							Next Dose
						</span>
						<span class="text-lg font-bold text-slate-900">{nextDose}</span>
					</div>
					<div class="rounded-2xl bg-slate-50 border border-slate-100 p-4 text-center">
						<span class="block text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">
							Status
						</span>
						<span class="text-lg font-bold {command === 'dispense' ? 'text-amber-600' : 'text-emerald-600'}">
							{command === 'dispense' ? 'Spinning...' : 'Ready'}
						</span>
					</div>
				</div>

				<!-- Dispense CTA -->
				<button
					onclick={triggerDispense}
					disabled={busy || command === 'dispense'}
					class="w-full py-4 px-6 rounded-2xl bg-teal-600 hover:bg-teal-700 active:scale-[0.98] disabled:bg-teal-600/60 disabled:cursor-not-allowed text-white font-bold text-lg shadow-lg shadow-teal-600/25 transition flex items-center justify-center gap-2.5 cursor-pointer"
				>
					{#if command === 'dispense'}
						<svg class="w-5 h-5 animate-spin" viewBox="0 0 24 24" fill="none">
							<circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
							<path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
						</svg>
						Dispensing...
					{:else}
						<svg class="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5">
							<path stroke-linecap="round" stroke-linejoin="round" d="M5.25 5.653c0-.856.917-1.398 1.667-.986l11.54 6.348a1.125 1.125 0 010 1.971l-11.54 6.347a1.125 1.125 0 01-1.667-.985V5.653z" />
						</svg>
						Dispense Now
					{/if}
				</button>

				<!-- Feedback Messages -->
				{#if statusMsg && command === 'dispense'}
					<p class="text-center text-sm font-medium text-teal-700 bg-teal-50 rounded-xl py-2 px-3">
						{statusMsg}
					</p>
				{/if}
				{#if errorMsg}
					<p class="text-center text-sm font-medium text-red-700 bg-red-50 rounded-xl py-2 px-3">
						{errorMsg}
					</p>
				{/if}

				{#if lastSynced}
					<p class="text-center text-xs text-slate-400">
						Last synced at {lastSynced}
					</p>
				{/if}
			</section>
		{/if}
	</main>
</div>