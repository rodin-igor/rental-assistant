const likeStatus = document.querySelector('[data-like-status]');
const likedResults = document.getElementById('liked-results');
let likedIds = null;
let likesLoading = false;
let likeWrite = null;

function writeWorkspace(send) {
  // The first write can set the workspace cookie. Let it finish across tabs.
  return navigator.locks?.request('rental-workspace-write', send) ?? send();
}

function showLikeState(button) {
  const liked = likedIds?.has(button.dataset.likeId) ?? false;
  button.setAttribute('aria-pressed', String(liked));
  button.disabled = likedIds === null || likesLoading || likeWrite !== null;
}

function refreshLikeButtons() {
  document.querySelectorAll('[data-like-id]').forEach(showLikeState);
}

function createLikeButton(id, title) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'secondary like-button';
  button.dataset.likeId = id;
  button.textContent = 'Like';
  button.setAttribute('aria-label', 'Like ' + title);
  showLikeState(button);
  return button;
}

async function loadLikes() {
  if (likesLoading || likeWrite) return;
  likesLoading = true;
  refreshLikeButtons();
  try {
    const response = await fetch('/likes');
    if (!response.ok) throw new Error('Could not load liked listings.');
    const listings = await response.json();
    likedIds = new Set(listings.map(listing => listing.id));
    if (likedResults) {
      likedResults.replaceChildren(...listings.map(listing => renderListingCard(listing, true)));
    }
    likeStatus.textContent = likedResults && !likedIds.size ? 'No liked listings yet.' : '';
  } catch {
    likeStatus.textContent = 'Could not load liked listings. Reload the page to try again.';
  } finally {
    likesLoading = false;
    refreshLikeButtons();
  }
}

async function updateLike(button) {
  const id = button.dataset.likeId;
  const liked = !likedIds.has(id);
  try {
    const response = await writeWorkspace(() => fetch('/likes/' + encodeURIComponent(id), {
      method: 'PUT',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({liked}),
    }));
    if (!response.ok) throw new Error('Could not update the liked listing.');
    if (liked) {
      likedIds.add(id);
      likeStatus.textContent = 'Listing liked.';
    } else {
      likedIds.delete(id);
      if (likedResults) button.closest('.listing-card').remove();
      likeStatus.textContent = likedResults && !likedIds.size
        ? 'No liked listings yet.' : 'Listing removed from likes.';
    }
    return true;
  } catch {
    likeStatus.textContent = 'Could not save this change. Please try again.';
    return false;
  }
}

document.addEventListener('click', event => {
  if (event.defaultPrevented || !(event.target instanceof Element)) return;
  const button = event.target.closest('[data-like-id]');
  if (button && !button.disabled) {
    likeWrite = updateLike(button);
    refreshLikeButtons();
    likeWrite.then(() => {
      likeWrite = null;
      refreshLikeButtons();
    });
    return;
  }
  const link = event.target.closest('a[href]');
  if (likeWrite && link?.origin === location.origin && !link.target
      && event.button === 0 && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
    event.preventDefault();
    likeWrite.then(saved => {
      if (saved) location.assign(link.href);
    });
  }
});
window.addEventListener('pageshow', event => {
  if (event.persisted) loadLikes();
});
loadLikes();
