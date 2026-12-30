// Gives each block of commands or code in the plugin guide a button that copies it.
for (const figure of document.querySelectorAll('figure:is(.sh, .blood, .rust)')) {
	const code = figure.querySelector('code');
	const button = document.createElement('button');
	button.className = 'button plain';
	button.type = 'button';
	button.textContent = 'Copy';
	figure.querySelector('figcaption').append(button);
	let timer;
	button.onclick = async () => {
		try {
			await navigator.clipboard.writeText(code.textContent);
			button.textContent = 'Copied';
		} catch {
			// The browser forbids it, so select the text for the reader to copy.
			getSelection().selectAllChildren(code);
			button.textContent = 'Selected';
		}
		clearTimeout(timer);
		timer = setTimeout(() => (button.textContent = 'Copy'), 1600);
	};
}
