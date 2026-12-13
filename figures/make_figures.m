function make_figures()
%MAKE_FIGURES  生成课程设计正文所需的全部图表。
%
% 用法（在 code/ 目录下）：matlab -batch "addpath('figures'); make_figures"
%
% 数据来源：
%   results/logs/best_routes_A-n32-k5.json   最优路径（图 5-1）
%   results/csv/e3_convergence.csv           收敛曲线（图 5-2）
%   results/csv/e3_summary.csv               变体统计（图 5-3、图 5-4）
%   results/csv/e2_ablation.csv              逐次运行结果（箱线图）
%   results/csv/e1_sensitivity.csv           参数敏感性（图 5-5）
%   results/csv/e4_scale.csv                 规模扩展（图 5-6）
%
% 输出为 PDF（供 XeLaTeX 插入，矢量）与 PNG（300 dpi，便于检查）。
% 图中标注统一用英文，避免中文字体嵌入带来的排版问题；中文图题在正文中给出。

root = fileparts(fileparts(mfilename('fullpath')));
csvdir = fullfile(root, 'results', 'csv');
logdir = fullfile(root, 'results', 'logs');
figdir = fullfile(root, 'results', 'figures');
if ~exist(figdir, 'dir'); mkdir(figdir); end

set(0, 'DefaultAxesFontName', 'Helvetica');
set(0, 'DefaultAxesFontSize', 9);
set(0, 'DefaultTextFontName', 'Helvetica');
set(0, 'DefaultLineLineWidth', 1.4);

% 统一配色：五条路径 + 对比曲线
colors = [0.121 0.466 0.705;
          0.890 0.467 0.196;
          0.172 0.627 0.172;
          0.839 0.153 0.157;
          0.580 0.404 0.741;
          0.549 0.337 0.294;
          0.400 0.400 0.400];
colors8 = colors;

fig_route_map(fullfile(logdir, 'best_routes_A-n32-k5.json'), ...
              fullfile(figdir, 'fig5-1_route_map'), colors);
fig_convergence(fullfile(csvdir, 'e3_convergence.csv'), ...
                fullfile(figdir, 'fig5-2_convergence'), colors);
fig_ablation_bar(fullfile(csvdir, 'e3_summary.csv'), ...
                 fullfile(figdir, 'fig5-3_ablation'), colors);
fig_box(fullfile(csvdir, 'e2_ablation.csv'), ...
        fullfile(figdir, 'fig5-4_box'), colors);
fig_sensitivity(fullfile(csvdir, 'e1_sensitivity.csv'), ...
                fullfile(figdir, 'fig5-5_sensitivity'), colors);
fig_scale(fullfile(csvdir, 'e4_scale.csv'), ...
          fullfile(figdir, 'fig5-6_scale'), colors);

fprintf('所有图表已生成到 %s\n', figdir);
end

% ======================================================================
function save_fig(fig, base)
set(fig, 'Color', 'w', 'Units', 'centimeters');
print(fig, [base '.pdf'], '-dpdf', '-painters');
print(fig, [base '.png'], '-dpng', '-r300');
close(fig);
end

% ======================================================================
function fig_route_map(jsonfile, base, colors)
data = jsondecode(fileread(jsonfile));
coords = data.coords;
routes = data.routes;
loads = data.loads;

fig = figure('Position', [100 100 760 560]);
hold on;
for k = 1:numel(routes)
    r = routes{k};
    if iscell(r); r = cell2mat(r); end
    r = r(:)';
    seq = [0, r, 0] + 1;              % JSON 中节点从 0 开始编号
    c = colors(mod(k-1, size(colors,1)) + 1, :);
    plot(coords(seq, 1), coords(seq, 2), '-', 'Color', c, 'LineWidth', 1.5);
    plot(coords(seq(2:end-1), 1), coords(seq(2:end-1), 2), 'o', ...
         'MarkerSize', 5.5, 'MarkerFaceColor', c, 'MarkerEdgeColor', 'w');
end
plot(coords(1,1), coords(1,2), 's', 'MarkerSize', 11, ...
     'MarkerFaceColor', [0.15 0.15 0.15], 'MarkerEdgeColor', 'k');
text(coords(1,1)+1.5, coords(1,2)+2.5, 'Depot', 'FontSize', 9, 'FontWeight', 'bold');

xlabel('x coordinate'); ylabel('y coordinate');
title(sprintf('%s: ACO+VND+CW prior, cost = %d, %d routes', ...
      data.instance, data.cost, numel(routes)));
axis equal; grid on; box on;
xlim([-3 105]); ylim([-3 105]);

% 图例：显示各路径载重，便于说明容量约束的满足情况
lg = cell(numel(routes), 1);
for k = 1:numel(routes)
    lg{k} = sprintf('route %d (load %d/%d)', k, loads(k), data.capacity);
end
legend(lg, 'Location', 'eastoutside', 'FontSize', 7.5);
save_fig(fig, base);
end

% ======================================================================
function fig_convergence(csvfile, base, colors)
T = readtable(csvfile, 'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
seeds = unique(T.seed);
iters = unique(T.iteration);
M = nan(numel(iters), numel(seeds));
for i = 1:numel(seeds)
    sub = T(T.seed == seeds(i), :);
    [~, order] = sort(sub.iteration);
    M(:, i) = sub.best_so_far(order);
end
mu = mean(M, 2);
lo = min(M, [], 2);
hi = max(M, [], 2);

fig = figure('Position', [100 100 640 420]);
hold on;
% 用浅色实心填充代替半透明，保证 -painters 导出 PDF 时不会丢失透明效果
fill([iters; flipud(iters)], [lo; flipud(hi)], [0.84 0.90 0.96], ...
     'EdgeColor', 'none');
plot(iters, mu, '-', 'Color', colors(1,:), 'LineWidth', 1.8);
yline(784, '--', 'Color', colors(4,:), 'LineWidth', 1.2);
text(iters(round(numel(iters)*0.55)), 790, 'known optimum = 784', ...
     'FontSize', 8, 'Color', colors(4,:));
xlabel('iteration'); ylabel('best tour length so far');
title('Convergence of ACO+VND+CW prior on A-n32-k5 (10 seeds)');
legend({'min-max range', 'mean of 10 runs'}, 'Location', 'northeast');
grid on; box on; xlim([1 max(iters)]);
ylim([775 max(hi)*1.02]);
save_fig(fig, base);
end

% ======================================================================
function fig_ablation_bar(csvfile, base, colors)
T = readtable(csvfile, 'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
T = T(strcmp(T.instance, 'A-n32-k5'), :);
[~, order] = sort(T.mean);
T = T(order, :);

fig = figure('Position', [100 100 700 420]);
b = bar(T.mean, 0.62, 'FaceColor', 'flat');
for k = 1:height(T)
    b.CData(k, :) = colors(mod(k-1, size(colors,1)) + 1, :);
end
hold on;
errorbar(1:height(T), T.mean, T.std, 'k.', 'LineWidth', 1.0, 'CapSize', 6);
yline(784, '--', 'Color', [0.3 0.3 0.3], 'LineWidth', 1.0, 'HandleVisibility', 'off');
text(0.55, 788, 'optimum = 784', 'FontSize', 8);
set(gca, 'XTick', 1:height(T), 'XTickLabel', T.variant, 'XTickLabelRotation', 25);
ylabel('mean tour length (10 runs)');
title('Ablation on A-n32-k5: contribution of local search and CW prior');
grid on; box on;
ylim([760 900]);
save_fig(fig, base);
end

% ======================================================================
function fig_box(csvfile, base, colors)
T = readtable(csvfile, 'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
T = T(strcmp(T.instance, 'A-n32-k5') & strcmp(T.kind, 'aco'), :);
names = unique(T.variant, 'stable');
data = [];
grp = {};
for k = 1:numel(names)
    sub = T(strcmp(T.variant, names{k}), :);
    data = [data; sub.cost];
    grp = [grp; repmat(names(k), height(sub), 1)];
end

fig = figure('Position', [100 100 700 400]);
boxchart(categorical(grp, names), data, 'BoxWidth', 0.55, ...
         'MarkerStyle', 'o', 'MarkerSize', 4);
hold on;
yline(784, '--', 'Color', [0.3 0.3 0.3], 'LineWidth', 1.0, 'HandleVisibility', 'off');
text(0.62, 789, 'optimum = 784', 'FontSize', 8);
ylim([770 920]);
ylabel('tour length over 10 runs');
title('Distribution of results on A-n32-k5');
grid on; box on;
save_fig(fig, base);
end

% ======================================================================
function fig_sensitivity(csvfile, base, colors)
T = readtable(csvfile, 'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
params = {'alpha', 'beta', 'rho', 'n_ants'};
modes = {'2opt', 'vnd'};

fig = figure('Position', [100 100 780 460]);
for p = 1:numel(params)
    subplot(2, 2, p);
    hold on;
    for m = 1:numel(modes)
        S = T(strcmp(T.mode, modes{m}) & strcmp(T.param, params{p}), :);
        vals = unique(S.value);
        mu = zeros(numel(vals), 1);
        sd = zeros(numel(vals), 1);
        for i = 1:numel(vals)
            c = S.cost(S.value == vals(i));
            mu(i) = mean(c);
            sd(i) = std(c);
        end
        errorbar(1:numel(vals), mu, sd, '-o', 'Color', colors(m,:), ...
                 'MarkerFaceColor', colors(m,:), 'MarkerSize', 4, 'CapSize', 4);
    end
    allv = T(strcmp(T.param, params{p}) & ismember(T.mode, modes), :);
    lo = min(allv.cost) - 8; hi = max(allv.cost) + 25;
    ylim([lo, hi]);
    set(gca, 'XTick', 1:3, 'XTickLabel', ...
        arrayfun(@(v) sprintf('%g', v), unique(S.value), 'UniformOutput', false));
    xlabel(params{p}); ylabel('mean tour length');
    title(sprintf('sensitivity to %s', params{p}));
    grid on; box on;
    if p == 1
        legend({'2-opt only', 'with VND'}, 'Location', 'northeast', 'FontSize', 7.5);
    end
end
sgtitle('Parameter sensitivity on A-n32-k5 (5 tuning seeds)');
save_fig(fig, base);
end

% ======================================================================
function fig_scale(csvfile, base, colors)
T = readtable(csvfile, 'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
variants = {'ACO', 'ACO+2opt', 'ACO+VND+CWprior'};
fig = figure('Position', [100 100 620 400]);
hold on;
for k = 1:numel(variants)
    S = T(strcmp(T.variant, variants{k}), :);
    if isempty(S); continue; end
    [~, order] = sort(S.customers);
    styles = {'-o', '--s', '-.^'};
    plot(S.customers(order), S.gap_best_pct(order), styles{k}, ...
         'Color', colors(k,:), 'MarkerFaceColor', colors(k,:), 'MarkerSize', 6);
end
xlabel('number of customers'); ylabel('gap to best known solution (%)');
title('Scalability: solution quality versus instance size');
set(gca, 'XTick', [15 31], 'XTickLabel', {'15 (P-n16-k8)', '31 (A-n32-k5)'});
legend(variants, 'Location', 'northeast', 'FontSize', 8);
grid on; box on;
save_fig(fig, base);
end
