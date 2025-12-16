using System.Security.Claims;
using Microsoft.AspNetCore.Components.Authorization;
using MediaToolkit.Web.Models;

namespace MediaToolkit.Web.Services;

public class AuthStateProvider : AuthenticationStateProvider
{
    private readonly ApiService _api;
    private User? _currentUser;
    private bool _isInitialized;

    public AuthStateProvider(ApiService api)
    {
        _api = api;
    }

    public User? CurrentUser => _currentUser;
    public bool IsAuthenticated => _currentUser != null;

    public override async Task<AuthenticationState> GetAuthenticationStateAsync()
    {
        if (!_isInitialized)
        {
            await InitializeAsync();
        }

        if (_currentUser == null)
        {
            return new AuthenticationState(new ClaimsPrincipal(new ClaimsIdentity()));
        }

        var claims = new[]
        {
            new Claim(ClaimTypes.NameIdentifier, _currentUser.Id),
            new Claim(ClaimTypes.Name, _currentUser.Name),
            new Claim(ClaimTypes.Email, _currentUser.Email),
            new Claim("domain", _currentUser.Domain)
        };

        var identity = new ClaimsIdentity(claims, "cookie");
        return new AuthenticationState(new ClaimsPrincipal(identity));
    }

    public async Task InitializeAsync()
    {
        if (_isInitialized) return;

        _currentUser = await _api.GetCurrentUserAsync();
        _isInitialized = true;
    }

    public async Task RefreshAsync()
    {
        _currentUser = await _api.GetCurrentUserAsync();
        NotifyAuthenticationStateChanged(GetAuthenticationStateAsync());
    }

    public async Task LogoutAsync()
    {
        await _api.LogoutAsync();
        _currentUser = null;
        NotifyAuthenticationStateChanged(GetAuthenticationStateAsync());
    }
}
