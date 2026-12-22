<script>
	import { onMount } from 'svelte';

	const TOTAL_SLOTS = 14;
	const SLOTS = Array.from({ length: TOTAL_SLOTS }, (_, i) => i + 1);

	let devices = $state([]);
	let activeCode = $state('');
	let newCodeInput = $state('');
	let newLabelInput = $state('');
	let showAddModal = $state(false);

	let currentSlot = $state(null);
	let command = $state('idle');
	let nextDose = $state('--');
	let lastConfirmed = $state('');
	let scheduleEnabled = $state(false);
	let scheduleTimes = $state(['08:00', '20:00']);
	let newTimeInput = $state('12:00');
	let logs = $state([]);

	let statusMsg = $state('');
	let errorMsg = $state('');
	let busy = $state(false);
	let savingSchedule = $state(false);
	let lastSynced = $state('');
	let activeTab = $state('overview');
	let pollTimer;

	onMount(() => {
		const rawDevices = localStorage.getItem('pillpal_devices');
		const rawActive = localStorage.getItem('pillpal_active');
		if (rawDevices) {
			try {
				devices = JSON.parse(rawDevices);
			} catch {
				devices = [];
			}
		}
		if (rawActive && devices.some((d) => d.code === rawActive)) {
			activeCode = rawActive;
			startPolling();
		} else if (devices.length > 0) {
			activeCode = devices[0].code;
			localStorage.setItem('pillpal_active', activeCode);
			startPolling();
		}
		return () => clearInterval(pollTimer);
	});

	function persistDevices() {
		localStorage.setItem('pillpal_devices', JSON.stringify(devices));
		if (activeCode) {
			localStorage.setItem('pillpal_active', activeCode);
		} else {
			localStorage.removeItem('pillpal_active');
		}
	}

	async function fetchStatus() {
		if (!activeCode) return;
		try {
			const res = await fetch(`/api/device?code=${encodeURIComponent(activeCode)}`, {
				cache: 'no-store'
			});
			const data = await res.json();
			if (!res.ok) {
				errorMsg = data.error || 'Could not reach PillPal.';
				command = 'idle';
				return;
			}
			errorMsg = '';
			currentSlot = Number(data.current_slot ?? 1);
			command = data.command ?? 'idle';
			nextDose = data.next_dose ?? 'Manual';
			lastConfirmed = data.last_confirmed ?? '';

			if (data.schedule && !savingSchedule) {
				scheduleEnabled = Boolean(data.schedule.enabled);
				if (Array.isArray(data.schedule.times)) {
					scheduleTimes = data.schedule.times;
				}
			}

			if (data.logs && typeof data.logs === 'object') {
				logs = Object.entries(data.logs)
					.map(([id, entry]) => ({ id, ...entry }))
					.sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
					.slice(0, 50);
			} else {
				logs = [];
			}

			lastSynced = new Date().toLocaleTimeString([], {
				hour: '2-digit',
				minute: '2-digit',
				second: '2-digit'
			});
		} catch {
			errorMsg = 'Network error while checking device.';
			command = 'idle';
		}
	}

	function startPolling() {
		clearInterval(pollTimer);
		fetchStatus();
		pollTimer = setInterval(fetchStatus, 2000);
	}

	function addDevice(e) {
		e.preventDefault();
		const code = newCodeInput.trim().toUpperCase();
		if (!code) return;
		const label = newLabelInput.trim() || `PillPal ${devices.length + 1}`;
		if (!devices.some((d) => d.code === code)) {
			devices = [...devices, { code, label }];
		}
		activeCode = code;
		newCodeInput = '';
		newLabelInput = '';
		showAddModal = false;
		persistDevices();
		startPolling();
	}

	function selectDevice(code) {
		activeCode = code;
		errorMsg = '';
		statusMsg = '';
		persistDevices();
		startPolling();
	}

	function removeDevice(code) {
		devices = devices.filter((d) => d.code !== code);
		if (activeCode === code) {
			activeCode = devices[0]?.code ?? '';
		}
		persistDevices();
		if (activeCode) {
			startPolling();
		} else {
			clearInterval(pollTimer);
			currentSlot = null;
			lastConfirmed = '';
			logs = [];
		}
	}

	async function triggerDispense() {
		if (!activeCode || busy || command === 'dispense') return;
		busy = true;
		statusMsg = 'Sending dispense signal...';
		errorMsg = '';
		try {
			const res = await fetch('/api/device', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ code: activeCode, action: 'dispense' })
			});
			const data = await res.json();
			if (!res.ok) {
				errorMsg = data.error || 'Failed to trigger dispense.';
				statusMsg = '';
			} else {
				command = 'dispense';
				statusMsg = 'Rotating carousel to next slot...';
			}
		} catch {
			errorMsg = 'Network error sending command.';
			statusMsg = '';
		} finally {
			busy = false;
		}
	}

	function addTimeSlot() {
		if (!newTimeInput || scheduleTimes.includes(newTimeInput)) return;
		scheduleTimes = [...scheduleTimes, newTimeInput].sort();
	}

	function removeTimeSlot(time) {
		scheduleTimes = scheduleTimes.filter((t) => t !== time);
	}

	async function saveSchedule() {
		if (!activeCode) return;
		savingSchedule = true;
		statusMsg = '';
		errorMsg = '';
		try {
			const res = await fetch('/api/device', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					code: activeCode,
					action: 'save_schedule',
					enabled: scheduleEnabled,
					times: scheduleTimes
				})
			});
			const data = await res.json();
			if (!res.ok) {
				errorMsg = data.error || 'Failed to save schedule.';
			} else {
				statusMsg = 'Schedule synced to PillPal device.';
				await fetchStatus();
			}
		} catch {
			errorMsg = 'Network error saving schedule.';
		} finally {
			savingSchedule = false;
		}
	}

	function formatTime(iso) {
		if (!iso) return 'Not yet';
		return new Date(iso).toLocaleString([], {
			month: 'short',
			day: 'numeric',
			hour: '2-digit',
			minute: '2-digit'
		});
	}

	function formatShortTime(hhmm) {
		if (!hhmm || !hhmm.includes(':')) return 'Manual';
		const [hStr, mStr] = hhmm.split(':');
		const h = Number(hStr);
		const suffix = h >= 12 ? 'PM' : 'AM';
		const hour12 = h % 12 || 12;
		return `${hour12}:${mStr} ${suffix}`;
	}

	function getSlotPos(slotNum, radius = 64) {
		const angle = ((slotNum - 1) / TOTAL_SLOTS) * Math.PI * 2 - Math.PI / 2;
		return {
			x: 80 + radius * Math.cos(angle),
			y: 80 + radius * Math.sin(angle)
		};
	}

	function getBadgeClasses(source) {
		if (source === 'Confirmed') return 'bg-emerald-100 text-emerald-700';
		if (source === 'Portal') return 'bg-orange-100 text-orange-700';
		if (source === 'Schedule') return 'bg-teal-100 text-teal-700';
		return 'bg-slate-200 text-slate-700';
	}

	let doseRows = $derived.by(() => {
		const activeTimes = scheduleTimes.length > 0 ? [...scheduleTimes].sort() : [];
		const perDay = activeTimes.length || 1;
		const today = new Date();
		const activeSlotNum = currentSlot ?? 1;

		return SLOTS.map((slot) => {
			const dayOffset = Math.floor((slot - activeSlotNum) / perDay);
			const timeIndex = ((slot - 1) % perDay + perDay) % perDay;
			const targetDate = new Date(today);
			targetDate.setDate(today.getDate() + (slot >= activeSlotNum ? Math.floor((slot - activeSlotNum) / perDay) : dayOffset));

			const dayLabel = targetDate.toLocaleDateString([], {
				weekday: 'short',
				month: 'short',
				day: 'numeric'
			});

			const scheduledTime = activeTimes.length > 0 ? formatShortTime(activeTimes[timeIndex]) : 'Manual';

			const confirmLog = logs.find(
				(entry) =>
					entry.source === 'Confirmed' &&
					typeof entry.message === 'string' &&
					new RegExp(`Slot\\s+${slot}\\b`, 'i').test(entry.message)
			);

			const dispenseLog = logs.find(
				(entry) =>
					(entry.source === 'Schedule' || entry.source === 'Portal') &&
					typeof entry.message === 'string' &&
					new RegExp(`slot\\s+${slot}/${TOTAL_SLOTS}`, 'i').test(entry.message)
			);

			let status = 'Upcoming';
			if (confirmLog) {
				status = 'Taken';
			} else if (slot === activeSlotNum) {
				status = 'Current';
			} else if (dispenseLog || slot < activeSlotNum) {
				status = 'Pending';
			}

			return {
				slot,
				dayLabel,
				scheduledTime,
				status,
				confirmedAt: confirmLog ? formatTime(confirmLog.timestamp) : '—',
				dispensedAt: dispenseLog ? formatTime(dispenseLog.timestamp) : '—'
			};
		});
	});

	let activeDevice = $derived(devices.find((d) => d.code === activeCode));
</script>

<div class="min-h-screen bg-gradient-to-br from-slate-50 via-teal-50/40 to-orange-50/30 text-slate-800 flex flex-col">
	<header class="sticky top-0 z-20 bg-white/80 backdrop-blur border-b border-slate-200/80">
		<div class="max-w-5xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
			<div class="flex items-center gap-3">
				<div class="w-10 h-10 rounded-xl bg-teal-600 text-white flex items-center justify-center shadow-md shadow-teal-600/20">
					<svg class="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
						<path stroke-linecap="round" stroke-linejoin="round" d="M12 3v18m9-9H3m15.364 6.364l-12.728-12.728m12.728 0L5.636 18.364" />
					</svg>
				</div>
				<div>
					<h1 class="text-xl font-extrabold tracking-tight text-slate-900 leading-none">PillPal</h1>
					<p class="text-xs font-medium text-slate-500">Multi-Device Care Portal</p>
				</div>
			</div>

			<button
				onclick={() => (showAddModal = true)}
				class="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-orange-500 hover:bg-orange-600 active:scale-[0.98] text-white text-sm font-bold shadow-md shadow-orange-500/20 transition cursor-pointer"
			>
				<svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5">
					<path stroke-linecap="round" stroke-linejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
				</svg>
				Add Device
			</button>
		</div>
	</header>

	<main class="flex-1 max-w-5xl w-full mx-auto px-4 sm:px-6 py-8">
		{#if devices.length === 0}
			<div class="max-w-md mx-auto bg-white rounded-3xl border border-slate-200/80 shadow-xl shadow-slate-200/50 p-8 text-center space-y-5 mt-8">
				<div class="w-16 h-16 mx-auto rounded-2xl bg-orange-100 text-orange-600 flex items-center justify-center">
					<svg class="w-8 h-8" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
						<path stroke-linecap="round" stroke-linejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
					</svg>
				</div>
				<div class="space-y-2">
					<h2 class="text-2xl font-extrabold text-slate-900">Manage all your PillPal boxes</h2>
					<p class="text-sm text-slate-500">
						Add one or multiple PillPal device codes to automate daily schedules, track orange-button dose confirmations, and trigger remote dispenses from one portal.
					</p>
				</div>
				<button
					onclick={() => (showAddModal = true)}
					class="w-full py-3.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-bold shadow-lg shadow-teal-600/25 transition cursor-pointer"
				>
					Connect Your First Device
				</button>
			</div>
		{:else}
			<div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
				<aside class="lg:col-span-4 space-y-4">
					<div class="bg-white rounded-3xl border border-slate-200/80 shadow-sm p-4 space-y-3">
						<div class="flex items-center justify-between px-1">
							<h2 class="text-xs font-bold uppercase tracking-wider text-slate-400">
								Connected Portals ({devices.length})
							</h2>
						</div>

						<div class="space-y-2">
							{#each devices as dev}
								{@const isSelected = dev.code === activeCode}
								<div class="flex items-center gap-2 p-2.5 rounded-2xl border transition {isSelected ? 'bg-teal-50/80 border-teal-300 shadow-sm' : 'bg-slate-50/60 border-transparent hover:bg-slate-100'}">
									<button
										onclick={() => selectDevice(dev.code)}
										class="flex-1 text-left flex items-center gap-3 cursor-pointer"
									>
										<span class="w-2.5 h-2.5 rounded-full {isSelected ? (errorMsg ? 'bg-red-500' : 'bg-emerald-500 animate-pulse') : 'bg-slate-300'}"></span>
										<div class="min-w-0">
											<p class="text-sm font-bold text-slate-900 truncate">{dev.label}</p>
											<p class="text-xs font-mono text-slate-500">{dev.code}</p>
										</div>
									</button>
									<button
										onclick={() => removeDevice(dev.code)}
										title="Remove device"
										class="p-1.5 rounded-lg text-slate-400 hover:text-red-600 hover:bg-red-50 transition cursor-pointer"
									>
										<svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
											<path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
										</svg>
									</button>
								</div>
							{/each}
						</div>

						<button
							onclick={() => (showAddModal = true)}
							class="w-full py-2.5 px-3 rounded-xl border-2 border-dashed border-slate-200 hover:border-orange-400 hover:text-orange-600 text-slate-500 text-sm font-semibold transition flex items-center justify-center gap-1.5 cursor-pointer"
						>
							+ Add another PillPal
						</button>
					</div>

					<div class="bg-slate-900 text-white rounded-3xl p-5 space-y-2 shadow-lg">
						<p class="text-xs font-bold uppercase tracking-wider text-orange-400">How It Works</p>
						<p class="text-sm font-medium text-slate-200 leading-relaxed">
							PillPal dispenses automatically on your saved schedule. Pressing the physical orange button logs confirmation that the dose was taken.
						</p>
					</div>
				</aside>

				<section class="lg:col-span-8 space-y-5">
					<div class="bg-white rounded-3xl border border-slate-200/80 shadow-xl shadow-slate-200/40 p-6 space-y-6">
						<div class="flex flex-wrap items-center justify-between gap-3">
							<div>
								<h2 class="text-2xl font-extrabold text-slate-900">{activeDevice?.label ?? activeCode}</h2>
								<p class="text-xs font-mono text-slate-500">Code: {activeCode} {lastSynced ? `• Synced ${lastSynced}` : ''}</p>
							</div>

							<div class="inline-flex bg-slate-100 p-1 rounded-xl">
								<button
									onclick={() => (activeTab = 'overview')}
									class="px-3.5 py-1.5 rounded-lg text-sm font-semibold transition cursor-pointer {activeTab === 'overview' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'}"
								>
									Overview
								</button>
								<button
									onclick={() => (activeTab = 'schedule')}
									class="px-3.5 py-1.5 rounded-lg text-sm font-semibold transition cursor-pointer {activeTab === 'schedule' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'}"
								>
									Schedule
								</button>
								<button
									onclick={() => (activeTab = 'logs')}
									class="px-3.5 py-1.5 rounded-lg text-sm font-semibold transition cursor-pointer {activeTab === 'logs' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'}"
								>
									Logs ({logs.length})
								</button>
							</div>
						</div>

						{#if errorMsg}
							<div class="rounded-xl bg-red-50 border border-red-200 px-4 py-3 text-sm font-medium text-red-700">
								{errorMsg}
							</div>
						{/if}
						{#if statusMsg}
							<div class="rounded-xl bg-teal-50 border border-teal-200 px-4 py-3 text-sm font-medium text-teal-800">
								{statusMsg}
							</div>
						{/if}

						{#if activeTab === 'overview'}
							<div class="grid grid-cols-1 sm:grid-cols-2 gap-6 items-center">
								<div class="flex justify-center">
									<div class="relative w-52 h-52 flex items-center justify-center">
										<svg viewBox="0 0 160 160" class="w-full h-full">
											<circle cx="80" cy="80" r="64" fill="none" stroke="#e2e8f0" stroke-width="6" />
											{#each SLOTS as slot}
												{@const pos = getSlotPos(slot)}
												{@const isActive = currentSlot === slot}
												<circle
													cx={pos.x}
													cy={pos.y}
													r={isActive ? 9 : 5.5}
													class="transition-all duration-300 {isActive ? 'fill-orange-500' : 'fill-slate-200'}"
												/>
											{/each}
										</svg>
										<div class="absolute inset-0 flex flex-col items-center justify-center">
											<span class="text-xs font-bold uppercase tracking-wider text-slate-400">Slot</span>
											<span class="text-5xl font-extrabold text-slate-900 tabular-nums">{currentSlot ?? '--'}</span>
											<span class="text-xs font-medium text-slate-400">of {TOTAL_SLOTS}</span>
										</div>
									</div>
								</div>

								<div class="space-y-3">
									<div class="grid grid-cols-2 gap-3">
										<div class="rounded-2xl bg-slate-50 border border-slate-100 p-4">
											<span class="block text-xs font-semibold uppercase text-slate-400 mb-1">Next Dose</span>
											<span class="text-lg font-extrabold text-slate-900">{nextDose}</span>
										</div>
										<div class="rounded-2xl bg-slate-50 border border-slate-100 p-4">
											<span class="block text-xs font-semibold uppercase text-slate-400 mb-1">Mode</span>
											<span class="text-lg font-extrabold {scheduleEnabled ? 'text-teal-600' : 'text-slate-600'}">
												{scheduleEnabled ? 'Auto' : 'Manual'}
											</span>
										</div>
									</div>

									<div class="rounded-2xl bg-emerald-50/70 border border-emerald-200/70 px-4 py-3 flex items-center justify-between">
										<span class="text-xs font-bold uppercase tracking-wide text-emerald-700">Last Confirmed</span>
										<span class="text-sm font-bold text-emerald-900">{formatTime(lastConfirmed)}</span>
									</div>

									<button
										onclick={triggerDispense}
										disabled={busy || command === 'dispense'}
										class="w-full py-4 px-6 rounded-2xl bg-orange-500 hover:bg-orange-600 active:scale-[0.98] disabled:bg-orange-400 disabled:cursor-not-allowed text-white font-bold text-lg shadow-lg shadow-orange-500/25 transition flex items-center justify-center gap-2.5 cursor-pointer"
									>
										{#if command === 'dispense'}
											<svg class="w-5 h-5 animate-spin" viewBox="0 0 24 24" fill="none">
												<circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
												<path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
											</svg>
											Dispensing...
										{:else}
											Dispense Now
										{/if}
									</button>
									<p class="text-xs text-center text-slate-400">
										Manual override for remote caregivers. Scheduled doses run automatically on the box.
									</p>
								</div>
							</div>
						{:else if activeTab === 'schedule'}
							<div class="space-y-5">
								<div class="flex items-center justify-between p-4 rounded-2xl bg-slate-50 border border-slate-200/70">
									<div>
										<h3 class="font-bold text-slate-900">Automatic Box Schedule</h3>
										<p class="text-sm text-slate-500">Syncs directly to your PillPal device so it dispenses automatically.</p>
									</div>
									<button
										onclick={() => (scheduleEnabled = !scheduleEnabled)}
										aria-label="Toggle schedule"
										class="w-14 h-8 rounded-full transition relative cursor-pointer {scheduleEnabled ? 'bg-teal-600' : 'bg-slate-300'}"
									>
										<span class="absolute top-1 left-1 w-6 h-6 rounded-full bg-white shadow transition-transform {scheduleEnabled ? 'translate-x-6' : ''}"></span>
									</button>
								</div>

								<div class="space-y-3">
									<div class="flex gap-2">
										<input
											type="time"
											bind:value={newTimeInput}
											class="flex-1 px-4 py-2.5 rounded-xl border border-slate-300 bg-white font-semibold text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500"
										/>
										<button
											onclick={addTimeSlot}
											class="px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-bold text-sm transition cursor-pointer"
										>
											Add Time
										</button>
									</div>

									<div class="flex flex-wrap gap-2">
										{#each scheduleTimes as t}
											<span class="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-teal-50 border border-teal-200 text-teal-800 font-bold text-sm">
												{t}
												<button
													onclick={() => removeTimeSlot(t)}
													class="text-teal-500 hover:text-red-600 cursor-pointer"
												>
													×
												</button>
											</span>
										{:else}
											<p class="text-sm text-slate-400">No daily times configured yet.</p>
										{/each}
									</div>
								</div>

								<button
									onclick={saveSchedule}
									disabled={savingSchedule}
									class="w-full py-3.5 rounded-xl bg-teal-600 hover:bg-teal-700 disabled:opacity-60 text-white font-bold shadow-lg shadow-teal-600/20 transition cursor-pointer"
								>
									{savingSchedule ? 'Syncing to Box...' : 'Save Schedule to PillPal'}
								</button>
							</div>
						{:else}
							<div class="space-y-2.5 max-h-80 overflow-y-auto pr-1">
								{#each logs as entry (entry.id)}
									<div class="flex items-start justify-between gap-3 p-3.5 rounded-2xl bg-slate-50 border border-slate-100">
										<div class="space-y-0.5">
											<span class="inline-block px-2 py-0.5 rounded-md text-xs font-bold uppercase {getBadgeClasses(entry.source)}">
												{entry.source ?? 'Device'}
											</span>
											<p class="text-sm font-medium text-slate-800">{entry.message}</p>
										</div>
										<span class="text-xs font-mono text-slate-400 whitespace-nowrap">
											{formatTime(entry.timestamp)}
										</span>
									</div>
								{:else}
									<p class="text-sm text-slate-400 text-center py-8">No dispense or confirmation logs yet for this device.</p>
								{/each}
							</div>
						{/if}
					</div>

					{#if activeTab === 'overview'}
						<div class="bg-white rounded-3xl border border-slate-200/80 shadow-xl shadow-slate-200/40 overflow-hidden">
							<div class="px-6 py-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
								<div>
									<h3 class="text-lg font-extrabold text-slate-900">14-Box Dose Sheet</h3>
									<p class="text-xs text-slate-500">Live confirmation tracking by box, day, and scheduled time.</p>
								</div>
								<span class="text-xs font-bold px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
									{doseRows.filter((r) => r.status === 'Taken').length} / {TOTAL_SLOTS} Taken
								</span>
							</div>

							<div class="overflow-x-auto">
								<table class="w-full text-left border-collapse text-sm">
									<thead>
										<tr class="bg-slate-50 text-slate-500 text-xs uppercase tracking-wider border-b border-slate-200">
											<th class="py-3 px-4 font-bold border-r border-slate-200/70">Box</th>
											<th class="py-3 px-4 font-bold border-r border-slate-200/70">Day</th>
											<th class="py-3 px-4 font-bold border-r border-slate-200/70">Time</th>
											<th class="py-3 px-4 font-bold border-r border-slate-200/70">Status</th>
											<th class="py-3 px-4 font-bold">Confirmed At</th>
										</tr>
									</thead>
									<tbody class="divide-y divide-slate-200/70">
										{#each doseRows as row (row.slot)}
											<tr class="transition {row.status === 'Current' ? 'bg-orange-50/70' : row.status === 'Taken' ? 'bg-emerald-50/40' : 'hover:bg-slate-50'}">
												<td class="py-2.5 px-4 font-mono font-bold text-slate-900 border-r border-slate-200/70">
													#{row.slot}
												</td>
												<td class="py-2.5 px-4 font-medium text-slate-700 border-r border-slate-200/70 whitespace-nowrap">
													{row.dayLabel}
												</td>
												<td class="py-2.5 px-4 font-mono text-slate-700 border-r border-slate-200/70 whitespace-nowrap">
													{row.scheduledTime}
												</td>
												<td class="py-2.5 px-4 border-r border-slate-200/70">
													{#if row.status === 'Taken'}
														<span class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-100 text-emerald-800">
															✓ Taken
														</span>
													{:else if row.status === 'Current'}
														<span class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-orange-100 text-orange-800">
															● Active
														</span>
													{:else if row.status === 'Pending'}
														<span class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-amber-100 text-amber-800">
															! Unconfirmed
														</span>
													{:else}
														<span class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-slate-100 text-slate-500">
															Upcoming
														</span>
													{/if}
												</td>
												<td class="py-2.5 px-4 font-mono text-xs text-slate-500 whitespace-nowrap">
													{row.confirmedAt}
												</td>
											</tr>
										{/each}
									</tbody>
								</table>
							</div>
						</div>
					{/if}
				</section>
			</div>
		{/if}
	</main>
</div>

{#if showAddModal}
	<div class="fixed inset-0 z-30 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
		<form
			onsubmit={addDevice}
			class="w-full max-w-md bg-white rounded-3xl shadow-2xl p-6 space-y-5"
		>
			<div class="flex items-center justify-between">
				<h2 class="text-xl font-extrabold text-slate-900">Add a PillPal Device</h2>
				<button
					type="button"
					onclick={() => (showAddModal = false)}
					class="text-slate-400 hover:text-slate-700 text-xl font-bold cursor-pointer"
				>
					×
				</button>
			</div>

			<div class="space-y-3">
				<div>
					<label for="dev-label" class="block text-sm font-semibold text-slate-700 mb-1">Portal Name</label>
					<input
						id="dev-label"
						type="text"
						placeholder="e.g. Grandma's Kitchen"
						bind:value={newLabelInput}
						class="w-full px-4 py-3 rounded-xl border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500"
					/>
				</div>
				<div>
					<label for="dev-code" class="block text-sm font-semibold text-slate-700 mb-1">Device Code</label>
					<input
						id="dev-code"
						type="text"
						placeholder="e.g. CC-4821"
						bind:value={newCodeInput}
						required
						class="w-full px-4 py-3 rounded-xl border border-slate-300 font-mono uppercase tracking-wider focus:outline-none focus:ring-2 focus:ring-teal-500"
					/>
				</div>
			</div>

			<div class="flex gap-3">
				<button
					type="button"
					onclick={() => (showAddModal = false)}
					class="flex-1 py-3 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold cursor-pointer"
				>
					Cancel
				</button>
				<button
					type="submit"
					class="flex-1 py-3 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-bold shadow-md shadow-teal-600/20 cursor-pointer"
				>
					Add Portal
				</button>
			</div>
		</form>
	</div>
{/if}