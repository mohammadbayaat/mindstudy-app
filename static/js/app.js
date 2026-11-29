document.addEventListener('click', (e) => {
  const sidebar = document.getElementById('sidebar');
  if (sidebar && sidebar.classList.contains('open')) {
    if (!sidebar.contains(e.target) && !e.target.closest('.icon-btn')) {
      sidebar.classList.remove('open');
    }
  }
});
