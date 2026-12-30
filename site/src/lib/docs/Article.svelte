<!-- Text from `render.ts`, with its looks. -->
<script lang="ts">
	let { html }: { html: string } = $props();
</script>

<div class="article">
	<!-- eslint-disable-next-line svelte/no-at-html-tags -- made from this repository's own files -->
	{@html html}
</div>

<style>
	.article :global {
		> * + * {
			margin-top: 18px;
		}
		h2 {
			margin-top: 60px;
			font-size: 44px;
			line-height: 0.9;
		}
		h2,
		h3 {
			scroll-margin-top: 24px;
		}
		h3 {
			margin-top: 40px;
		}
		h2 a,
		h3 a {
			color: inherit;
			text-decoration: none;
		}
		p,
		li {
			max-width: 70ch;
			color: #d8d3ce;
			text-wrap: pretty;
		}
		ul,
		ol {
			padding-left: 22px;
		}
		li + li {
			margin-top: 8px;
		}
		li::marker {
			color: var(--gray);
		}
		code,
		pre {
			font-family: ui-monospace, Menlo, Consolas, monospace;
		}
		:not(pre) > code {
			padding: 1px 5px 2px;
			background: var(--soil);
			font-size: 0.86em;
			overflow-wrap: anywhere;
		}
		pre {
			overflow-x: auto;
			margin: 0;
			padding: 18px 20px;
			background: #1d1b1a;
			box-shadow: inset 0 3px #2c2927;
			color: #e9e5e1;
			font-size: 14px;
			line-height: 1.6;
			tab-size: 4;
		}
		.comment {
			color: #9a948f;
		}
		.string,
		.number {
			color: #e5c07f;
		}
		.word {
			color: var(--blood-light);
		}
		.type {
			color: #a9d2c4;
		}
		.mark {
			color: #c3bdb7;
		}
		figure {
			margin-inline: 0;
			background: #1d1b1a;
		}
		figcaption {
			display: flex;
			align-items: center;
			justify-content: space-between;
			min-height: 44px;
			padding: 0 0 2px 20px;
			background: #2c2927;
			color: var(--soft);
			font: 400 21px/1 var(--pixel);
		}
		figcaption button {
			min-width: 80px;
			min-height: 44px;
			margin-bottom: -2px;
			padding: 2px 12px 6px;
			font-size: 21px;
		}
		figure pre {
			box-shadow: none;
		}
		/* Commands have to be readable to the end. Code keeps its shape. */
		.sh pre {
			white-space: pre-wrap;
			overflow-wrap: anywhere;
		}
		/* A signature in the reference, with what it does right below. */
		pre.signature {
			margin-top: 30px;
			padding: 10px 14px;
			white-space: pre-wrap;
			overflow-wrap: anywhere;
		}
		.signature + p {
			margin-top: 10px;
			padding-left: 14px;
		}
		/* As the game shows it. */
		.chat {
			max-width: none;
			padding: 10px 16px 13px;
			background: #000;
			color: #fff;
			font: 400 26px/1.1 var(--pixel);
		}
		.chain {
			display: flex;
			flex-wrap: wrap;
			gap: 10px 0;
			padding: 0;
			list-style: none;
		}
		.chain li {
			display: flex;
			align-items: center;
			margin: 0;
			color: var(--paper);
			font: 400 24px/1 var(--pixel);
		}
		.chain span {
			padding: 10px 14px 13px;
			background: var(--soil);
			box-shadow: inset 3px 3px #171615, inset -3px -3px #454240;
		}
		.chain li:not(:last-child)::after {
			content: '';
			width: 28px;
			height: 6px;
			background: var(--blood);
		}
		.table {
			overflow-x: auto;
		}
		table {
			width: 100%;
			border-collapse: collapse;
			font-size: 15px;
		}
		th,
		td {
			padding: 9px 16px 9px 0;
			border-bottom: 1px solid #373432;
			color: #d8d3ce;
			font-weight: 400;
			text-align: left;
			vertical-align: top;
		}
		th {
			color: var(--soft);
		}
	}
</style>
