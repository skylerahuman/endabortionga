// Mount the same map bundle that previously ran on the home page.
globalThis.__sveltekit_16djygn = { env: { PUBLIC_SITE_ENV: 'prd' } };
const target = document.getElementById('movement-map');

try {
	const [{ M: MovementMap }, { m: mount }] = await Promise.all([
		import('./map/BCu18FGX.js'),
		import('./map/COwYch1z.js')
	]);
	target.replaceChildren();
	mount(MovementMap, { target });
} catch (error) {
	target.textContent = 'The map could not load. Please refresh to try again.';
	console.error(error);
}
